"""Ingestion orchestrator: scheduling, deduplication, discovery, and event pipeline execution."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from outrun.config import Settings
from outrun.db.models import (
    AssetRecord,
    DataSourceRecord,
    EventRecord,
    EventSourceRecord,
    IngestionJobRecord,
    IngestionRunRecord,
    InstrumentRecord,
    IssuerRecord,
    MarketRecord,
    ObservationRecord,
    VenueRecord,
    utc_now,
)
from outrun.discovery import EntityDiscoveryService
from outrun.domain import SubjectType
from outrun.errors import NotFoundError
from outrun.ingestion import IngestionAdapter, build_default_adapters
from outrun.intelligence import EventIntelligencePipeline

logger = logging.getLogger("outrun.runtime")


class IngestionOrchestrator:
    """Executes ingestion adapters safely with persistence, deduplication, and backoff."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        *,
        adapters: list[IngestionAdapter] | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.adapters: dict[str, IngestionAdapter] = {
            adapter.job_id: adapter for adapter in (adapters or build_default_adapters())
        }

    def sync_jobs(self) -> list[IngestionJobRecord]:
        """Ensure every registered adapter has a persistent IngestionJobRecord."""

        now = utc_now()
        records: list[IngestionJobRecord] = []
        for job_id, adapter in self.adapters.items():
            # Ensure referenced DataSource exists so FK integrity is satisfied.
            if self.session.get(DataSourceRecord, adapter.source_id) is None:
                self.session.add(
                    DataSourceRecord(
                        id=adapter.source_id,
                        name=adapter.adapter_name,
                        source_type="other",
                        reliability_tier="secondary_aggregator",
                        default_evidence_status="observed",
                        is_active=True,
                        extra_metadata={"auto_registered": True},
                        created_at=now,
                        updated_at=now,
                    )
                )
                self.session.flush()

            configured = adapter.is_configured(self.settings)
            job = self.session.get(IngestionJobRecord, job_id)
            if job is None:
                job = IngestionJobRecord(
                    id=job_id,
                    adapter_name=adapter.adapter_name,
                    source_id=adapter.source_id,
                    description=adapter.description,
                    interval_seconds=adapter.interval_seconds,
                    enabled=True,
                    requires_credentials=adapter.requires_credentials,
                    credentials_configured=configured,
                    status="idle" if configured else "credentials_required",
                    next_run_at=now if configured else None,
                    config={},
                    created_at=now,
                    updated_at=now,
                )
                self.session.add(job)
            else:
                job.description = adapter.description
                job.requires_credentials = adapter.requires_credentials
                job.credentials_configured = configured
                if not configured:
                    job.status = "credentials_required"
                elif job.status == "credentials_required":
                    job.status = "idle"
                    job.next_run_at = now
                job.updated_at = now
            records.append(job)

        self.session.commit()
        return records

    def _subject_exists(self, subject_type: SubjectType, subject_id: str) -> bool:
        model_map = {
            SubjectType.ASSET: AssetRecord,
            SubjectType.INSTRUMENT: InstrumentRecord,
            SubjectType.ISSUER: IssuerRecord,
            SubjectType.VENUE: VenueRecord,
            SubjectType.MARKET: MarketRecord,
            SubjectType.EVENT: EventRecord,
        }
        return self.session.get(model_map[subject_type], subject_id) is not None

    def execute_job(
        self,
        job_id: str,
        *,
        http_client: httpx.Client | None = None,
    ) -> IngestionRunRecord:
        """Run a single ingestion job end-to-end with audit logging and failure isolation."""

        adapter = self.adapters.get(job_id)
        job = self.session.get(IngestionJobRecord, job_id)
        if adapter is None or job is None:
            raise NotFoundError(f"Ingestion job '{job_id}' not found")

        started = utc_now()
        t0 = time.perf_counter()
        run_id = f"run:{uuid4().hex[:14]}"

        if not adapter.is_configured(self.settings):
            job.credentials_configured = False
            job.status = "credentials_required"
            job.updated_at = started
            run = IngestionRunRecord(
                id=run_id,
                job_id=job.id,
                source_id=job.source_id,
                status="skipped",
                started_at=started,
                finished_at=started,
                duration_ms=0,
                error_message="Required provider API credentials are not configured.",
                details={"requires_credentials": True},
            )
            self.session.add(run)
            self.session.commit()
            return run

        job.status = "running"
        job.last_run_at = started
        job.total_runs += 1
        job.updated_at = started

        run = IngestionRunRecord(
            id=run_id,
            job_id=job.id,
            source_id=job.source_id,
            status="running",
            started_at=started,
            details={},
        )
        self.session.add(run)
        self.session.commit()

        created_count = 0
        updated_count = 0
        dedup_count = 0
        discoveries_created = 0
        events_processed = 0

        try:
            batch = adapter.fetch(self.settings, client=http_client)
            received_at = utc_now()

            # 1. Process entity discoveries first so entities exist before observations.
            if batch.discoveries:
                discovery_service = EntityDiscoveryService(self.session)
                outcomes = discovery_service.process_discoveries(
                    batch.discoveries, source_id=adapter.source_id
                )
                for outcome in outcomes:
                    if outcome.created_new_candidate:
                        discoveries_created += 1
                    if outcome.resolution_status == "auto_created":
                        created_count += 1

            # 2. Deduplicate and append normalized observations (never overwriting history!).
            for obs in batch.observations:
                if not self._subject_exists(obs.subject_type, obs.subject_id):
                    continue

                prior = self.session.scalar(
                    select(ObservationRecord)
                    .where(
                        ObservationRecord.source_id == adapter.source_id,
                        ObservationRecord.subject_type == obs.subject_type.value,
                        ObservationRecord.subject_id == obs.subject_id,
                        ObservationRecord.metric == obs.metric,
                        ObservationRecord.observed_at == obs.observed_at,
                    )
                    .order_by(ObservationRecord.received_at.desc())
                )
                if prior is not None and prior.value == obs.value:
                    dedup_count += 1
                    continue

                supersedes_id = prior.id if prior is not None else None
                self.session.add(
                    ObservationRecord(
                        id=f"observation:{uuid4().hex[:16]}",
                        subject_type=obs.subject_type.value,
                        subject_id=obs.subject_id,
                        metric=obs.metric,
                        value=obs.value,
                        unit=obs.unit,
                        source_id=adapter.source_id,
                        observed_at=obs.observed_at,
                        received_at=received_at,
                        evidence_status=obs.evidence_status.value,
                        information_kind=obs.information_kind.value,
                        supersedes_observation_id=supersedes_id,
                        is_test_fixture=False,
                        extra_metadata=dict(obs.metadata),
                        created_at=received_at,
                    )
                )
                created_count += 1

            self.session.commit()

            # 3. Deduplicate and record normalized events, then trigger intelligence pipeline.
            new_event_ids: list[str] = []
            for ev in batch.events:
                existing_ev = self.session.get(EventRecord, ev.id)
                if existing_ev is not None:
                    dedup_count += 1
                    continue

                self.session.add(
                    EventRecord(
                        id=ev.id,
                        title=ev.title,
                        category=ev.category,
                        summary=ev.summary,
                        occurred_at=ev.occurred_at,
                        recorded_at=received_at,
                        region=ev.region,
                        severity=ev.severity,
                        evidence_status=ev.evidence_status.value,
                        information_kind=ev.information_kind.value,
                        is_test_fixture=False,
                        extra_metadata=dict(ev.metadata),
                        created_at=received_at,
                        updated_at=received_at,
                    )
                )
                self.session.flush()
                self.session.add(
                    EventSourceRecord(
                        event_id=ev.id,
                        source_id=adapter.source_id,
                        reference_url=ev.reference_url,
                        cited_at=received_at,
                        excerpt=ev.excerpt,
                        created_at=received_at,
                    )
                )
                created_count += 1
                new_event_ids.append(ev.id)

            self.session.commit()

            # Run automated event-to-market intelligence pipeline on newly ingested events.
            if new_event_ids:
                pipeline = EventIntelligencePipeline(self.session)
                for ev_id in new_event_ids:
                    pipeline.process_event(ev_id)
                    events_processed += 1

            finished = utc_now()
            duration_ms = int((time.perf_counter() - t0) * 1000)

            job.status = "succeeded"
            job.last_success_at = finished
            job.next_run_at = finished + timedelta(seconds=job.interval_seconds)
            job.consecutive_failures = 0
            job.last_error = None
            job.updated_at = finished

            run.status = "succeeded"
            run.finished_at = finished
            run.duration_ms = duration_ms
            run.records_fetched = batch.total_fetched
            run.records_created = created_count
            run.records_updated = updated_count
            run.records_deduplicated = dedup_count
            run.discoveries_created = discoveries_created
            run.events_processed = events_processed
            run.details = dict(batch.details)
            self.session.commit()

            logger.info(
                "ingestion_job_succeeded",
                extra={
                    "job_id": job.id,
                    "source_id": job.source_id,
                    "records_fetched": batch.total_fetched,
                    "records_created": created_count,
                    "records_deduplicated": dedup_count,
                    "discoveries_created": discoveries_created,
                    "events_processed": events_processed,
                    "duration_ms": duration_ms,
                },
            )
            return run

        except Exception as exc:
            self.session.rollback()
            finished = utc_now()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            error_text = f"{type(exc).__name__}: {exc}"

            job_ref = self.session.get(IngestionJobRecord, job_id)
            run_ref = self.session.get(IngestionRunRecord, run_id)
            if job_ref is not None:
                job_ref.consecutive_failures += 1
                job_ref.total_failures += 1
                job_ref.status = "degraded" if job_ref.consecutive_failures < 3 else "failed"
                job_ref.last_error = error_text[:2000]
                # Exponential retry backoff capped at 1 hour so failing providers recover cleanly.
                backoff_s = min(3600, max(30, 30 * (2 ** (job_ref.consecutive_failures - 1))))
                job_ref.next_run_at = finished + timedelta(seconds=backoff_s)
                job_ref.updated_at = finished
            if run_ref is not None:
                run_ref.status = "failed"
                run_ref.finished_at = finished
                run_ref.duration_ms = duration_ms
                run_ref.error_message = error_text[:2000]
            self.session.commit()

            logger.warning(
                "ingestion_job_failed",
                extra={
                    "job_id": job_id,
                    "error": error_text,
                    "duration_ms": duration_ms,
                },
            )
            return run_ref or run

    def run_due_jobs(self) -> list[dict[str, Any]]:
        """Execute all enabled, configured jobs whose next_run_at is due."""

        now = utc_now()
        due_jobs = self.session.scalars(
            select(IngestionJobRecord).where(
                IngestionJobRecord.enabled.is_(True),
                IngestionJobRecord.credentials_configured.is_(True),
                (IngestionJobRecord.next_run_at.is_(None))
                | (IngestionJobRecord.next_run_at <= now),
            )
        ).all()

        results: list[dict[str, Any]] = []
        for job in due_jobs:
            run = self.execute_job(job.id)
            results.append(
                {
                    "job_id": job.id,
                    "run_id": run.id,
                    "status": run.status,
                    "records_created": run.records_created,
                    "records_deduplicated": run.records_deduplicated,
                    "discoveries_created": run.discoveries_created,
                    "events_processed": run.events_processed,
                    "error_message": run.error_message,
                }
            )
        return results
