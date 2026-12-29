"""Pydantic schemas for observations, global events, and composite intelligence views."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from outrun.domain import (
    EventEntityRelationship,
    EvidenceStatus,
    InformationKind,
    SubjectType,
)

from .common import (
    CanonicalId,
    FiniteDecimal,
    NonEmptyStr,
    OptionalNonEmptyStr,
    UTCDateTime,
)
from .registry import (
    AssetResponse,
    InstrumentResponse,
    IssuerResponse,
    MarketResponse,
    VenueResponse,
)

# --- Observations (Append-Only) ---


class ObservationCreate(BaseModel):
    id: CanonicalId | None = None
    subject_type: SubjectType
    subject_id: CanonicalId
    metric: NonEmptyStr
    value: FiniteDecimal
    unit: OptionalNonEmptyStr = None
    source_id: CanonicalId
    observed_at: UTCDateTime
    received_at: UTCDateTime | None = Field(
        default=None,
        description="UTC time Outrun received the observation; defaults to server UTC now.",
    )
    evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    information_kind: InformationKind = InformationKind.OBSERVED_FACT
    supersedes_observation_id: CanonicalId | None = Field(
        default=None,
        description="Optional ID of an earlier observation this record corrects or supersedes.",
    )
    is_test_fixture: bool = Field(
        default=False,
        description="Explicit flag separating test fixture records from real market observations.",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)


class ObservationResponse(BaseModel):
    id: str
    subject_type: str
    subject_id: str
    metric: str
    value: Decimal
    unit: str | None
    source_id: str
    source_name: str | None = None
    source_reliability_tier: str | None = None
    observed_at: datetime
    received_at: datetime
    evidence_status: str
    information_kind: str
    supersedes_observation_id: str | None
    is_test_fixture: bool
    observation_age_seconds: float
    is_stale: bool
    metadata: dict[str, Any]
    created_at: datetime


# --- Global Events ---


class EventSourceLinkCreate(BaseModel):
    source_id: CanonicalId
    reference_url: OptionalNonEmptyStr = None
    cited_at: UTCDateTime | None = None
    excerpt: OptionalNonEmptyStr = None


class EventSourceLinkResponse(BaseModel):
    source_id: str
    source_name: str | None = None
    source_reliability_tier: str | None = None
    reference_url: str | None = None
    cited_at: datetime | None = None
    excerpt: str | None = None
    created_at: datetime


class EventEntityLinkCreate(BaseModel):
    entity_type: SubjectType
    entity_id: CanonicalId
    relationship_type: EventEntityRelationship = EventEntityRelationship.MENTIONED
    epistemic_status: InformationKind = InformationKind.OBSERVED_FACT
    confidence: FiniteDecimal | None = None
    notes: OptionalNonEmptyStr = None

    @field_validator("entity_type")
    @classmethod
    def _disallow_event_self_link(cls, value: SubjectType) -> SubjectType:
        if value == SubjectType.EVENT:
            raise ValueError("entity_type must refer to a financial registry entity, not event")
        return value

    @field_validator("confidence")
    @classmethod
    def _validate_confidence_range(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and (value < Decimal("0") or value > Decimal("1")):
            raise ValueError("confidence must be between 0 and 1")
        return value


class EventEntityLinkResponse(BaseModel):
    entity_type: str
    entity_id: str
    relationship_type: str
    epistemic_status: str
    confidence: Decimal | None = None
    notes: str | None = None
    created_at: datetime


class EventCreate(BaseModel):
    id: CanonicalId | None = None
    title: NonEmptyStr
    category: NonEmptyStr
    summary: NonEmptyStr
    occurred_at: UTCDateTime
    recorded_at: UTCDateTime | None = Field(
        default=None,
        description="UTC time Outrun recorded the event; defaults to server UTC now.",
    )
    region: OptionalNonEmptyStr = None
    severity: OptionalNonEmptyStr = None
    evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    information_kind: InformationKind = InformationKind.OBSERVED_FACT
    is_test_fixture: bool = False
    sources: list[EventSourceLinkCreate] = Field(
        min_length=1,
        description="At least one registered data source is required for event provenance.",
    )
    entities: list[EventEntityLinkCreate] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EventResponse(BaseModel):
    id: str
    title: str
    category: str
    summary: str
    occurred_at: datetime
    recorded_at: datetime
    region: str | None
    severity: str | None
    evidence_status: str
    information_kind: str
    is_test_fixture: bool
    sources: list[EventSourceLinkResponse]
    entities: list[EventEntityLinkResponse]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Composite Intelligence Views ---


class MarketContextResponse(BaseModel):
    """Complete canonical market relationship graph and sourced observations."""

    market: MarketResponse
    venue: VenueResponse
    instrument: InstrumentResponse
    underlying_assets: list[AssetResponse]
    observations: list[ObservationResponse]
    linked_events: list[EventResponse]


class AssetIntelligenceResponse(BaseModel):
    """Unified intelligence snapshot for an asset, its markets, observations, and events."""

    asset: AssetResponse
    issuer: IssuerResponse | None = None
    instruments: list[InstrumentResponse]
    markets: list[MarketResponse]
    venues: list[VenueResponse]
    observations: list[ObservationResponse]
    linked_events: list[EventResponse]
