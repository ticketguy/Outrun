"""Intelligence service for observations, global events, and relational context views."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from outrun.db.models import (
    AssetRecord,
    DataSourceRecord,
    EventEntityRecord,
    EventRecord,
    EventSourceRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    IssuerRecord,
    MarketRecord,
    ObservationRecord,
    VenueRecord,
    utc_now,
)
from outrun.domain import SubjectType
from outrun.errors import ConflictError, NotFoundError, ReferenceNotFoundError, ValidationError
from outrun.schemas import (
    AssetIntelligenceResponse,
    EventCreate,
    EventEntityLinkCreate,
    EventEntityLinkResponse,
    EventResponse,
    MarketContextResponse,
    ObservationCreate,
    ObservationResponse,
    PaginatedResponse,
)

from .mappers import (
    to_asset_response,
    to_event_entity_response,
    to_event_response,
    to_instrument_response,
    to_issuer_response,
    to_market_response,
    to_observation_response,
    to_venue_response,
)
from .registry import RegistryService


def _new_canonical_id(prefix: str) -> str:
    return f"{prefix}:{uuid4().hex[:16]}"


class IntelligenceService:
    """Manages immutable sourced observations, global events, and composite intelligence queries."""

    def __init__(self, session: Session, *, default_staleness_seconds: int = 300) -> None:
        self.session = session
        self.registry = RegistryService(session)
        self.default_staleness_seconds = default_staleness_seconds

    # --- Append-Only Observations ---

    def record_observation(
        self,
        payload: ObservationCreate,
        *,
        staleness_seconds: int | None = None,
    ) -> ObservationResponse:
        observation_id = payload.id or _new_canonical_id("observation")
        if self.session.get(ObservationRecord, observation_id) is not None:
            raise ConflictError(
                f"Observation '{observation_id}' already exists; observations are append-only "
                "and cannot be overwritten"
            )

        self.registry.ensure_entity_exists(payload.subject_type, payload.subject_id)

        source = self.session.get(DataSourceRecord, payload.source_id)
        if source is None:
            raise ReferenceNotFoundError(f"Data source '{payload.source_id}' does not exist")

        if payload.supersedes_observation_id is not None:
            prior = self.session.get(ObservationRecord, payload.supersedes_observation_id)
            if prior is None:
                raise ReferenceNotFoundError(
                    f"Superseded observation '{payload.supersedes_observation_id}' does not exist"
                )
            if (
                prior.subject_type != payload.subject_type.value
                or prior.subject_id != payload.subject_id
            ):
                raise ValidationError(
                    "supersedes_observation_id must refer to an observation for the same subject"
                )

        now = utc_now()
        received_at = payload.received_at or now
        record = ObservationRecord(
            id=observation_id,
            subject_type=payload.subject_type.value,
            subject_id=payload.subject_id,
            metric=payload.metric,
            value=payload.value,
            unit=payload.unit,
            source_id=payload.source_id,
            observed_at=payload.observed_at,
            received_at=received_at,
            evidence_status=payload.evidence_status.value,
            information_kind=payload.information_kind.value,
            supersedes_observation_id=payload.supersedes_observation_id,
            is_test_fixture=payload.is_test_fixture,
            extra_metadata=payload.metadata,
            created_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        record.source = source
        return to_observation_response(
            record,
            staleness_seconds=staleness_seconds or self.default_staleness_seconds,
        )

    def get_observation(
        self,
        observation_id: str,
        *,
        staleness_seconds: int | None = None,
    ) -> ObservationResponse:
        record = self.session.get(ObservationRecord, observation_id)
        if record is None:
            raise NotFoundError(f"Observation '{observation_id}' not found")
        return to_observation_response(
            record,
            staleness_seconds=staleness_seconds or self.default_staleness_seconds,
        )

    def list_observations(
        self,
        *,
        subject_type: SubjectType | None = None,
        subject_id: str | None = None,
        metric: str | None = None,
        source_id: str | None = None,
        evidence_status: str | None = None,
        information_kind: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        as_of_received_at: datetime | None = None,
        include_test_fixtures: bool = True,
        latest_only: bool = False,
        staleness_seconds: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[ObservationResponse]:
        stmt = select(ObservationRecord).options(selectinload(ObservationRecord.source))
        if subject_type is not None:
            stmt = stmt.where(ObservationRecord.subject_type == subject_type.value)
        if subject_id is not None:
            stmt = stmt.where(ObservationRecord.subject_id == subject_id)
        if metric is not None:
            stmt = stmt.where(ObservationRecord.metric == metric)
        if source_id is not None:
            stmt = stmt.where(ObservationRecord.source_id == source_id)
        if evidence_status is not None:
            stmt = stmt.where(ObservationRecord.evidence_status == evidence_status)
        if information_kind is not None:
            stmt = stmt.where(ObservationRecord.information_kind == information_kind)
        if observed_from is not None:
            stmt = stmt.where(ObservationRecord.observed_at >= observed_from)
        if observed_to is not None:
            stmt = stmt.where(ObservationRecord.observed_at <= observed_to)
        if as_of_received_at is not None:
            stmt = stmt.where(ObservationRecord.received_at <= as_of_received_at)
        if not include_test_fixtures:
            stmt = stmt.where(ObservationRecord.is_test_fixture.is_(False))

        ordered = stmt.order_by(
            ObservationRecord.observed_at.desc(),
            ObservationRecord.received_at.desc(),
            ObservationRecord.created_at.desc(),
            ObservationRecord.id.asc(),
        )

        threshold = staleness_seconds or self.default_staleness_seconds
        ref_time = as_of_received_at or utc_now()

        if latest_only:
            all_rows = self.session.scalars(ordered).all()
            deduped: list[ObservationRecord] = []
            seen: set[tuple[str, str, str, str]] = set()
            for row in all_rows:
                key = (row.subject_type, row.subject_id, row.metric, row.source_id)
                if key not in seen:
                    seen.add(key)
                    deduped.append(row)
            total = len(deduped)
            page_rows = deduped[offset : offset + limit]
        else:
            total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            page_rows = self.session.scalars(ordered.limit(limit).offset(offset)).all()

        return PaginatedResponse(
            items=[
                to_observation_response(
                    r, reference_time=ref_time, staleness_seconds=threshold
                )
                for r in page_rows
            ],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(page_rows)) < total,
        )

    # --- Global Events ---

    def _load_event(self, event_id: str) -> EventRecord:
        stmt = (
            select(EventRecord)
            .options(
                selectinload(EventRecord.source_links).selectinload(EventSourceRecord.source),
                selectinload(EventRecord.entity_links),
            )
            .where(EventRecord.id == event_id)
        )
        record = self.session.scalar(stmt)
        if record is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        return record

    def record_event(self, payload: EventCreate) -> EventResponse:
        event_id = payload.id or _new_canonical_id("event")
        if self.session.get(EventRecord, event_id) is not None:
            raise ConflictError(f"Event '{event_id}' already exists")

        seen_sources: set[str] = set()
        for src in payload.sources:
            if src.source_id in seen_sources:
                raise ValidationError(f"Duplicate source_id '{src.source_id}' in event sources")
            seen_sources.add(src.source_id)
            if self.session.get(DataSourceRecord, src.source_id) is None:
                raise ReferenceNotFoundError(f"Data source '{src.source_id}' does not exist")

        seen_entity_keys: set[tuple[str, str, str]] = set()
        for entity_link in payload.entities:
            key = (
                entity_link.entity_type.value,
                entity_link.entity_id,
                entity_link.relationship_type.value,
            )
            if key in seen_entity_keys:
                raise ValidationError(
                    f"Duplicate entity link for {entity_link.entity_type.value}:"
                    f"{entity_link.entity_id} ({entity_link.relationship_type.value})"
                )
            seen_entity_keys.add(key)
            self.registry.ensure_entity_exists(entity_link.entity_type, entity_link.entity_id)

        now = utc_now()
        recorded_at = payload.recorded_at or now
        record = EventRecord(
            id=event_id,
            title=payload.title,
            category=payload.category,
            summary=payload.summary,
            occurred_at=payload.occurred_at,
            recorded_at=recorded_at,
            region=payload.region,
            severity=payload.severity,
            evidence_status=payload.evidence_status.value,
            information_kind=payload.information_kind.value,
            is_test_fixture=payload.is_test_fixture,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)

        for src in payload.sources:
            self.session.add(
                EventSourceRecord(
                    event_id=event_id,
                    source_id=src.source_id,
                    reference_url=src.reference_url,
                    cited_at=src.cited_at,
                    excerpt=src.excerpt,
                    created_at=now,
                )
            )

        for entity_link in payload.entities:
            self.session.add(
                EventEntityRecord(
                    event_id=event_id,
                    entity_type=entity_link.entity_type.value,
                    entity_id=entity_link.entity_id,
                    relationship_type=entity_link.relationship_type.value,
                    epistemic_status=entity_link.epistemic_status.value,
                    confidence=entity_link.confidence,
                    notes=entity_link.notes,
                    created_at=now,
                )
            )

        self.session.commit()
        return to_event_response(self._load_event(event_id))

    def get_event(self, event_id: str) -> EventResponse:
        return to_event_response(self._load_event(event_id))

    def link_event_entity(
        self, event_id: str, payload: EventEntityLinkCreate
    ) -> EventEntityLinkResponse:
        if self.session.get(EventRecord, event_id) is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        self.registry.ensure_entity_exists(payload.entity_type, payload.entity_id)

        pk = (
            event_id,
            payload.entity_type.value,
            payload.entity_id,
            payload.relationship_type.value,
        )
        if self.session.get(EventEntityRecord, pk) is not None:
            raise ConflictError(
                f"Event '{event_id}' already has a '{payload.relationship_type.value}' link "
                f"to {payload.entity_type.value} '{payload.entity_id}'"
            )

        link = EventEntityRecord(
            event_id=event_id,
            entity_type=payload.entity_type.value,
            entity_id=payload.entity_id,
            relationship_type=payload.relationship_type.value,
            epistemic_status=payload.epistemic_status.value,
            confidence=payload.confidence,
            notes=payload.notes,
            created_at=utc_now(),
        )
        self.session.add(link)
        self.session.commit()
        self.session.refresh(link)
        return to_event_entity_response(link)

    def list_events(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
        region: str | None = None,
        severity: str | None = None,
        source_id: str | None = None,
        entity_type: SubjectType | None = None,
        entity_id: str | None = None,
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
        include_test_fixtures: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[EventResponse]:
        stmt = select(EventRecord).options(
            selectinload(EventRecord.source_links).selectinload(EventSourceRecord.source),
            selectinload(EventRecord.entity_links),
        )
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    EventRecord.id.ilike(pattern),
                    EventRecord.title.ilike(pattern),
                    EventRecord.summary.ilike(pattern),
                )
            )
        if category:
            stmt = stmt.where(EventRecord.category == category)
        if region:
            stmt = stmt.where(EventRecord.region == region)
        if severity:
            stmt = stmt.where(EventRecord.severity == severity)
        if source_id:
            stmt = stmt.join(EventSourceRecord).where(EventSourceRecord.source_id == source_id)
        if entity_type is not None or entity_id is not None:
            stmt = stmt.join(EventEntityRecord)
            if entity_type is not None:
                stmt = stmt.where(EventEntityRecord.entity_type == entity_type.value)
            if entity_id is not None:
                stmt = stmt.where(EventEntityRecord.entity_id == entity_id)
        if occurred_from is not None:
            stmt = stmt.where(EventRecord.occurred_at >= occurred_from)
        if occurred_to is not None:
            stmt = stmt.where(EventRecord.occurred_at <= occurred_to)
        if not include_test_fixtures:
            stmt = stmt.where(EventRecord.is_test_fixture.is_(False))

        count_subq = stmt.with_only_columns(EventRecord.id).distinct().subquery()
        total = self.session.scalar(select(func.count()).select_from(count_subq)) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(EventRecord.occurred_at.desc(), EventRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .unique()
            .all()
        )
        return PaginatedResponse(
            items=[to_event_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Composite Intelligence Views ---

    def _find_events_for_entities(
        self, entity_pairs: list[tuple[str, str]]
    ) -> list[EventResponse]:
        if not entity_pairs:
            return []
        conditions = [
            (EventEntityRecord.entity_type == etype) & (EventEntityRecord.entity_id == eid)
            for etype, eid in entity_pairs
        ]
        event_ids = (
            self.session.scalars(
                select(EventEntityRecord.event_id).where(or_(*conditions)).distinct()
            ).all()
        )
        if not event_ids:
            return []
        stmt = (
            select(EventRecord)
            .options(
                selectinload(EventRecord.source_links).selectinload(EventSourceRecord.source),
                selectinload(EventRecord.entity_links),
            )
            .where(EventRecord.id.in_(event_ids))
            .order_by(EventRecord.occurred_at.desc(), EventRecord.id.asc())
        )
        return [to_event_response(e) for e in self.session.scalars(stmt).unique().all()]

    def get_market_context(
        self,
        market_id: str,
        *,
        staleness_seconds: int | None = None,
    ) -> MarketContextResponse:
        market = self.session.get(MarketRecord, market_id)
        if market is None:
            raise NotFoundError(f"Market '{market_id}' not found")

        venue = self.session.get(VenueRecord, market.venue_id)
        if venue is None:  # pragma: no cover - prevented by FK
            raise NotFoundError(f"Venue '{market.venue_id}' not found")

        instrument = self.registry._load_instrument(market.instrument_id)
        underlying_assets = [
            link.asset for link in instrument.asset_links if link.asset is not None
        ]

        obs_rows = self.session.scalars(
            select(ObservationRecord)
            .options(selectinload(ObservationRecord.source))
            .where(
                ObservationRecord.subject_type == SubjectType.MARKET.value,
                ObservationRecord.subject_id == market.id,
            )
            .order_by(
                ObservationRecord.observed_at.desc(),
                ObservationRecord.received_at.desc(),
                ObservationRecord.id.asc(),
            )
        ).all()

        entity_pairs: list[tuple[str, str]] = [
            (SubjectType.MARKET.value, market.id),
            (SubjectType.INSTRUMENT.value, instrument.id),
            (SubjectType.VENUE.value, venue.id),
            *[(SubjectType.ASSET.value, a.id) for a in underlying_assets],
        ]
        linked_events = self._find_events_for_entities(entity_pairs)

        threshold = staleness_seconds or self.default_staleness_seconds
        return MarketContextResponse(
            market=to_market_response(market),
            venue=to_venue_response(venue),
            instrument=to_instrument_response(instrument),
            underlying_assets=[to_asset_response(a) for a in underlying_assets],
            observations=[
                to_observation_response(o, staleness_seconds=threshold) for o in obs_rows
            ],
            linked_events=linked_events,
        )

    def get_asset_intelligence(
        self,
        asset_id: str,
        *,
        staleness_seconds: int | None = None,
    ) -> AssetIntelligenceResponse:
        asset = self.session.get(AssetRecord, asset_id)
        if asset is None:
            raise NotFoundError(f"Asset '{asset_id}' not found")

        issuer = (
            self.session.get(IssuerRecord, asset.issuer_id)
            if asset.issuer_id is not None
            else None
        )

        instruments = (
            self.session.scalars(
                select(InstrumentRecord)
                .options(
                    selectinload(InstrumentRecord.asset_links).selectinload(
                        InstrumentAssetRecord.asset
                    )
                )
                .join(InstrumentAssetRecord)
                .where(InstrumentAssetRecord.asset_id == asset.id)
                .order_by(InstrumentRecord.id.asc())
            )
            .unique()
            .all()
        )
        instrument_ids = [inst.id for inst in instruments]

        markets: list[MarketRecord] = []
        if instrument_ids:
            markets = (
                self.session.scalars(
                    select(MarketRecord)
                    .where(MarketRecord.instrument_id.in_(instrument_ids))
                    .order_by(MarketRecord.id.asc())
                ).all()
            )
        market_ids = [m.id for m in markets]
        venue_ids = sorted({m.venue_id for m in markets})

        venues: list[VenueRecord] = []
        if venue_ids:
            venues = (
                self.session.scalars(
                    select(VenueRecord)
                    .where(VenueRecord.id.in_(venue_ids))
                    .order_by(VenueRecord.id.asc())
                ).all()
            )

        # Collect observations for the asset itself, its instruments, and its markets.
        subject_conditions = [
            (ObservationRecord.subject_type == SubjectType.ASSET.value)
            & (ObservationRecord.subject_id == asset.id)
        ]
        if instrument_ids:
            subject_conditions.append(
                (ObservationRecord.subject_type == SubjectType.INSTRUMENT.value)
                & (ObservationRecord.subject_id.in_(instrument_ids))
            )
        if market_ids:
            subject_conditions.append(
                (ObservationRecord.subject_type == SubjectType.MARKET.value)
                & (ObservationRecord.subject_id.in_(market_ids))
            )

        obs_rows = self.session.scalars(
            select(ObservationRecord)
            .options(selectinload(ObservationRecord.source))
            .where(or_(*subject_conditions))
            .order_by(
                ObservationRecord.observed_at.desc(),
                ObservationRecord.received_at.desc(),
                ObservationRecord.id.asc(),
            )
        ).all()

        entity_pairs: list[tuple[str, str]] = [(SubjectType.ASSET.value, asset.id)]
        if issuer is not None:
            entity_pairs.append((SubjectType.ISSUER.value, issuer.id))
        entity_pairs.extend((SubjectType.INSTRUMENT.value, iid) for iid in instrument_ids)
        entity_pairs.extend((SubjectType.MARKET.value, mid) for mid in market_ids)
        linked_events = self._find_events_for_entities(entity_pairs)

        threshold = staleness_seconds or self.default_staleness_seconds
        return AssetIntelligenceResponse(
            asset=to_asset_response(asset),
            issuer=to_issuer_response(issuer) if issuer is not None else None,
            instruments=[to_instrument_response(inst) for inst in instruments],
            markets=[to_market_response(m) for m in markets],
            venues=[to_venue_response(v) for v in venues],
            observations=[
                to_observation_response(o, staleness_seconds=threshold) for o in obs_rows
            ],
            linked_events=linked_events,
        )
