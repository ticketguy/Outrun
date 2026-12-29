"""Operational endpoints for autonomous runtime status, ingestion jobs, runs, and discovery."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from outrun.api.dependencies import PaginationParams, get_app_settings, get_db, get_pagination
from outrun.config import Settings
from outrun.db.models import (
    AssetRecord,
    DataSourceRecord,
    DiscoveryCandidateRecord,
    EventRecord,
    IngestionJobRecord,
    IngestionRunRecord,
    InstrumentRecord,
    IntelligenceAnalysisRecord,
    IssuerRecord,
    MarketRecord,
    ObservationRecord,
    VenueRecord,
)
from outrun.discovery import EntityDiscoveryService
from outrun.native import native_backend_name
from outrun.reference import populate_reference_universe
from outrun.runtime import IngestionOrchestrator
from outrun.schemas import PaginatedResponse

router = APIRouter(tags=["runtime"])


class IngestionJobResponse(BaseModel):
    id: str
    adapter_name: str
    source_id: str
    description: str | None
    interval_seconds: int
    enabled: bool
    requires_credentials: bool
    credentials_configured: bool
    status: str
    last_run_at: datetime | None
    last_success_at: datetime | None
    next_run_at: datetime | None
    consecutive_failures: int
    total_runs: int
    total_failures: int
    last_error: str | None


class IngestionRunResponse(BaseModel):
    id: str
    job_id: str
    source_id: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    records_fetched: int
    records_created: int
    records_updated: int
    records_deduplicated: int
    discoveries_created: int
    events_processed: int
    error_message: str | None
    details: dict[str, Any]


class DiscoveryCandidateResponse(BaseModel):
    id: str
    source_id: str
    entity_type: str
    external_identifier: str
    proposed_canonical_id: str
    proposed_name: str
    resolution_status: str
    resolved_entity_id: str | None
    confidence: Decimal
    ambiguity_reason: str | None
    evidence: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DiscoveryReviewRequest(BaseModel):
    decision: str = Field(..., description="'approved' or 'rejected'")
    resolved_entity_id: str | None = None
    notes: str | None = None


def _to_job_response(job: IngestionJobRecord) -> IngestionJobResponse:
    return IngestionJobResponse(
        id=job.id,
        adapter_name=job.adapter_name,
        source_id=job.source_id,
        description=job.description,
        interval_seconds=job.interval_seconds,
        enabled=job.enabled,
        requires_credentials=job.requires_credentials,
        credentials_configured=job.credentials_configured,
        status=job.status,
        last_run_at=job.last_run_at,
        last_success_at=job.last_success_at,
        next_run_at=job.next_run_at,
        consecutive_failures=job.consecutive_failures,
        total_runs=job.total_runs,
        total_failures=job.total_failures,
        last_error=job.last_error,
    )


def _to_run_response(run: IngestionRunRecord) -> IngestionRunResponse:
    return IngestionRunResponse(
        id=run.id,
        job_id=run.job_id,
        source_id=run.source_id,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        records_fetched=run.records_fetched,
        records_created=run.records_created,
        records_updated=run.records_updated,
        records_deduplicated=run.records_deduplicated,
        discoveries_created=run.discoveries_created,
        events_processed=run.events_processed,
        error_message=run.error_message,
        details=run.details or {},
    )


def _to_candidate_response(c: DiscoveryCandidateRecord) -> DiscoveryCandidateResponse:
    return DiscoveryCandidateResponse(
        id=c.id,
        source_id=c.source_id,
        entity_type=c.entity_type,
        external_identifier=c.external_identifier,
        proposed_canonical_id=c.proposed_canonical_id,
        proposed_name=c.proposed_name,
        resolution_status=c.resolution_status,
        resolved_entity_id=c.resolved_entity_id,
        confidence=c.confidence,
        ambiguity_reason=c.ambiguity_reason,
        evidence=c.evidence or {},
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.get(
    "/runtime/status", summary="Autonomous worker, source health, and knowledge base status"
)
def get_runtime_status(
    request: Request,
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    runtime = getattr(request.app.state, "runtime", None)
    worker_state = runtime.snapshot() if runtime is not None else {"worker_running": False}

    counts = {
        "data_sources": session.scalar(select(func.count(DataSourceRecord.id))) or 0,
        "issuers": session.scalar(select(func.count(IssuerRecord.id))) or 0,
        "assets": session.scalar(select(func.count(AssetRecord.id))) or 0,
        "instruments": session.scalar(select(func.count(InstrumentRecord.id))) or 0,
        "venues": session.scalar(select(func.count(VenueRecord.id))) or 0,
        "markets": session.scalar(select(func.count(MarketRecord.id))) or 0,
        "observations": session.scalar(select(func.count(ObservationRecord.id))) or 0,
        "live_observations": session.scalar(
            select(func.count(ObservationRecord.id)).where(
                ObservationRecord.is_test_fixture.is_(False)
            )
        )
        or 0,
        "events": session.scalar(select(func.count(EventRecord.id))) or 0,
        "analyses": session.scalar(select(func.count(IntelligenceAnalysisRecord.id))) or 0,
        "discovery_candidates": session.scalar(select(func.count(DiscoveryCandidateRecord.id)))
        or 0,
        "discoveries_needing_review": session.scalar(
            select(func.count(DiscoveryCandidateRecord.id)).where(
                DiscoveryCandidateRecord.resolution_status == "needs_review"
            )
        )
        or 0,
    }

    jobs = session.scalars(select(IngestionJobRecord).order_by(IngestionJobRecord.id.asc())).all()
    status_breakdown: dict[str, int] = {}
    for j in jobs:
        status_breakdown[j.status] = status_breakdown.get(j.status, 0) + 1

    return {
        "worker": worker_state,
        "native_stats_backend": native_backend_name(),
        "registry_counts": counts,
        "job_status_summary": status_breakdown,
        "jobs_total": len(jobs),
    }


@router.post(
    "/runtime/seed-reference",
    summary="Idempotently populate or reconcile Outrun's canonical reference universe",
)
def seed_reference_universe(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    stats = populate_reference_universe(session)
    orchestrator = IngestionOrchestrator(session, settings)
    jobs = orchestrator.sync_jobs()
    return {
        "reference_universe": stats.to_dict(),
        "jobs_registered": len(jobs),
    }


@router.get(
    "/runtime/jobs",
    response_model=list[IngestionJobResponse],
    summary="List all scheduled ingestion jobs and source health",
)
def list_ingestion_jobs(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[IngestionJobResponse]:
    orchestrator = IngestionOrchestrator(session, settings)
    jobs = orchestrator.sync_jobs()
    return [_to_job_response(j) for j in sorted(jobs, key=lambda x: x.id)]


@router.post(
    "/runtime/jobs/{job_id}/run",
    response_model=IngestionRunResponse,
    summary="Trigger a specific ingestion job immediately",
)
def trigger_ingestion_job(
    job_id: str,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IngestionRunResponse:
    orchestrator = IngestionOrchestrator(session, settings)
    orchestrator.sync_jobs()
    run = orchestrator.execute_job(job_id)
    return _to_run_response(run)


@router.post(
    "/runtime/run-cycle",
    summary="Run all currently due ingestion jobs immediately",
)
def trigger_due_cycle(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    orchestrator = IngestionOrchestrator(session, settings)
    orchestrator.sync_jobs()
    results = orchestrator.run_due_jobs()
    return {"jobs_executed": len(results), "results": results}


@router.get(
    "/runtime/runs",
    response_model=PaginatedResponse[IngestionRunResponse],
    summary="List recent ingestion execution runs",
)
def list_ingestion_runs(
    job_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    session: Session = Depends(get_db),
) -> PaginatedResponse[IngestionRunResponse]:
    stmt = select(IngestionRunRecord)
    if job_id:
        stmt = stmt.where(IngestionRunRecord.job_id == job_id)
    if status_filter:
        stmt = stmt.where(IngestionRunRecord.status == status_filter)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(IngestionRunRecord.started_at.desc())
        .limit(pagination.limit)
        .offset(pagination.offset)
    ).all()
    return PaginatedResponse(
        items=[_to_run_response(r) for r in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
        has_more=(pagination.offset + len(rows)) < total,
    )


@router.get(
    "/discovery/candidates",
    response_model=PaginatedResponse[DiscoveryCandidateResponse],
    summary="List automatically discovered entities and ambiguous candidates needing review",
)
def list_discovery_candidates(
    resolution_status: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    session: Session = Depends(get_db),
) -> PaginatedResponse[DiscoveryCandidateResponse]:
    service = EntityDiscoveryService(session)
    rows, total = service.list_candidates(
        resolution_status=resolution_status,
        entity_type=entity_type,
        source_id=source_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return PaginatedResponse(
        items=[_to_candidate_response(c) for c in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
        has_more=(pagination.offset + len(rows)) < total,
    )


@router.post(
    "/discovery/candidates/{candidate_id}/review",
    response_model=DiscoveryCandidateResponse,
    summary="Approve or reject a flagged entity discovery candidate",
)
def review_discovery_candidate(
    candidate_id: str,
    payload: DiscoveryReviewRequest,
    session: Session = Depends(get_db),
) -> DiscoveryCandidateResponse:
    service = EntityDiscoveryService(session)
    updated = service.review_candidate(
        candidate_id,
        decision=payload.decision,
        resolved_entity_id=payload.resolved_entity_id,
        notes=payload.notes,
    )
    return _to_candidate_response(updated)
