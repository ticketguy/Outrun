"""Mappers translating SQLAlchemy ORM records into validated API response schemas."""

from __future__ import annotations

from datetime import datetime, timezone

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
)
from outrun.schemas import (
    AssetResponse,
    DataSourceResponse,
    EventEntityLinkResponse,
    EventResponse,
    EventSourceLinkResponse,
    InstrumentAssetLinkResponse,
    InstrumentResponse,
    IssuerResponse,
    MarketResponse,
    ObservationResponse,
    VenueResponse,
)


def to_data_source_response(record: DataSourceRecord) -> DataSourceResponse:
    return DataSourceResponse(
        id=record.id,
        name=record.name,
        source_type=record.source_type,
        publisher=record.publisher,
        url=record.url,
        description=record.description,
        reliability_tier=record.reliability_tier,
        default_evidence_status=record.default_evidence_status,
        is_active=record.is_active,
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_issuer_response(record: IssuerRecord) -> IssuerResponse:
    return IssuerResponse(
        id=record.id,
        name=record.name,
        legal_name=record.legal_name,
        issuer_type=record.issuer_type,
        jurisdiction=record.jurisdiction,
        website=record.website,
        description=record.description,
        identifiers=record.identifiers or {},
        status=record.status,
        source_id=record.source_id,
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_asset_response(record: AssetRecord) -> AssetResponse:
    return AssetResponse(
        id=record.id,
        name=record.name,
        asset_class=record.asset_class,
        issuer_id=record.issuer_id,
        description=record.description,
        identifiers=record.identifiers or {},
        status=record.status,
        source_id=record.source_id,
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_instrument_asset_link_response(
    link: InstrumentAssetRecord,
) -> InstrumentAssetLinkResponse:
    return InstrumentAssetLinkResponse(
        instrument_id=link.instrument_id,
        asset_id=link.asset_id,
        asset_name=link.asset.name if link.asset is not None else None,
        asset_class=link.asset.asset_class if link.asset is not None else None,
        relationship_role=link.relationship_role,
        weight=link.weight,
        notes=link.notes,
        created_at=link.created_at,
    )


def to_instrument_response(record: InstrumentRecord) -> InstrumentResponse:
    return InstrumentResponse(
        id=record.id,
        name=record.name,
        kind=record.kind,
        symbol=record.symbol,
        issuer_id=record.issuer_id,
        custodian_id=record.custodian_id,
        description=record.description,
        identifiers=record.identifiers or {},
        status=record.status,
        source_id=record.source_id,
        metadata=record.extra_metadata or {},
        assets=[to_instrument_asset_link_response(link) for link in record.asset_links],
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_venue_response(record: VenueRecord) -> VenueResponse:
    return VenueResponse(
        id=record.id,
        name=record.name,
        venue_type=record.venue_type,
        mic=record.mic,
        jurisdiction=record.jurisdiction,
        website=record.website,
        timezone=record.timezone_name,
        description=record.description,
        operator_issuer_id=record.operator_issuer_id,
        identifiers=record.identifiers or {},
        status=record.status,
        source_id=record.source_id,
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_market_response(record: MarketRecord) -> MarketResponse:
    return MarketResponse(
        id=record.id,
        instrument_id=record.instrument_id,
        venue_id=record.venue_id,
        quote_currency=record.quote_currency,
        quote_asset_id=record.quote_asset_id,
        venue_symbol=record.venue_symbol,
        market_type=record.market_type,
        status=record.status,
        source_id=record.source_id,
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def to_observation_response(
    record: ObservationRecord,
    *,
    reference_time: datetime | None = None,
    staleness_seconds: int = 300,
) -> ObservationResponse:
    now = reference_time or datetime.now(timezone.utc)
    age_seconds = max(0.0, (now - record.observed_at).total_seconds())
    return ObservationResponse(
        id=record.id,
        subject_type=record.subject_type,
        subject_id=record.subject_id,
        metric=record.metric,
        value=record.value,
        unit=record.unit,
        source_id=record.source_id,
        source_name=record.source.name if record.source is not None else None,
        source_reliability_tier=(
            record.source.reliability_tier if record.source is not None else None
        ),
        observed_at=record.observed_at,
        received_at=record.received_at,
        evidence_status=record.evidence_status,
        information_kind=record.information_kind,
        supersedes_observation_id=record.supersedes_observation_id,
        is_test_fixture=record.is_test_fixture,
        observation_age_seconds=round(age_seconds, 3),
        is_stale=age_seconds > float(staleness_seconds),
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
    )


def to_event_source_response(link: EventSourceRecord) -> EventSourceLinkResponse:
    return EventSourceLinkResponse(
        source_id=link.source_id,
        source_name=link.source.name if link.source is not None else None,
        source_reliability_tier=link.source.reliability_tier if link.source is not None else None,
        reference_url=link.reference_url,
        cited_at=link.cited_at,
        excerpt=link.excerpt,
        created_at=link.created_at,
    )


def to_event_entity_response(link: EventEntityRecord) -> EventEntityLinkResponse:
    return EventEntityLinkResponse(
        entity_type=link.entity_type,
        entity_id=link.entity_id,
        relationship_type=link.relationship_type,
        epistemic_status=link.epistemic_status,
        confidence=link.confidence,
        notes=link.notes,
        created_at=link.created_at,
    )


def to_event_response(record: EventRecord) -> EventResponse:
    return EventResponse(
        id=record.id,
        title=record.title,
        category=record.category,
        summary=record.summary,
        occurred_at=record.occurred_at,
        recorded_at=record.recorded_at,
        region=record.region,
        severity=record.severity,
        evidence_status=record.evidence_status,
        information_kind=record.information_kind,
        is_test_fixture=record.is_test_fixture,
        sources=[to_event_source_response(link) for link in record.source_links],
        entities=[to_event_entity_response(link) for link in record.entity_links],
        metadata=record.extra_metadata or {},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
