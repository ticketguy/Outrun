"""Pydantic schemas for canonical registry entities."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from outrun.domain import (
    AssetClass,
    EvidenceStatus,
    InstrumentAssetRole,
    InstrumentKind,
    IssuerType,
    RegistryStatus,
    ReliabilityTier,
    SourceType,
)

from .common import CanonicalId, FiniteDecimal, NonEmptyStr, OptionalNonEmptyStr

# --- Data Sources ---


class DataSourceCreate(BaseModel):
    id: CanonicalId | None = None
    name: NonEmptyStr
    source_type: SourceType
    publisher: OptionalNonEmptyStr = None
    url: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    reliability_tier: ReliabilityTier = ReliabilityTier.SECONDARY_AGGREGATOR
    default_evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    is_active: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class DataSourceUpdate(BaseModel):
    name: OptionalNonEmptyStr = None
    source_type: SourceType | None = None
    publisher: OptionalNonEmptyStr = None
    url: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    reliability_tier: ReliabilityTier | None = None
    default_evidence_status: EvidenceStatus | None = None
    is_active: bool | None = None
    metadata: dict[str, Any] | None = None


class DataSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    source_type: str
    publisher: str | None
    url: str | None
    description: str | None
    reliability_tier: str
    default_evidence_status: str
    is_active: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Issuers ---


class IssuerCreate(BaseModel):
    id: CanonicalId | None = None
    name: NonEmptyStr
    legal_name: OptionalNonEmptyStr = None
    issuer_type: IssuerType = IssuerType.CORPORATION
    jurisdiction: OptionalNonEmptyStr = None
    website: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] = Field(default_factory=dict)
    status: RegistryStatus = RegistryStatus.ACTIVE
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IssuerUpdate(BaseModel):
    name: OptionalNonEmptyStr = None
    legal_name: OptionalNonEmptyStr = None
    issuer_type: IssuerType | None = None
    jurisdiction: OptionalNonEmptyStr = None
    website: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] | None = None
    status: RegistryStatus | None = None
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] | None = None


class IssuerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    legal_name: str | None
    issuer_type: str
    jurisdiction: str | None
    website: str | None
    description: str | None
    identifiers: dict[str, Any]
    status: str
    source_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Assets ---


class AssetCreate(BaseModel):
    id: CanonicalId | None = None
    name: NonEmptyStr
    asset_class: AssetClass
    issuer_id: CanonicalId | None = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] = Field(default_factory=dict)
    status: RegistryStatus = RegistryStatus.ACTIVE
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AssetUpdate(BaseModel):
    name: OptionalNonEmptyStr = None
    asset_class: AssetClass | None = None
    issuer_id: CanonicalId | None = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] | None = None
    status: RegistryStatus | None = None
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] | None = None


class AssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    asset_class: str
    issuer_id: str | None
    description: str | None
    identifiers: dict[str, Any]
    status: str
    source_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Instruments & Underlying Asset Links ---


class InstrumentAssetLinkCreate(BaseModel):
    asset_id: CanonicalId
    relationship_role: InstrumentAssetRole = InstrumentAssetRole.UNDERLYING
    weight: FiniteDecimal | None = None
    notes: OptionalNonEmptyStr = None


class InstrumentAssetLinkResponse(BaseModel):
    instrument_id: str
    asset_id: str
    asset_name: str | None = None
    asset_class: str | None = None
    relationship_role: str
    weight: Decimal | None = None
    notes: str | None = None
    created_at: datetime


class InstrumentCreate(BaseModel):
    id: CanonicalId | None = None
    name: NonEmptyStr
    kind: InstrumentKind
    symbol: OptionalNonEmptyStr = None
    issuer_id: CanonicalId | None = None
    custodian_id: CanonicalId | None = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] = Field(default_factory=dict)
    status: RegistryStatus = RegistryStatus.ACTIVE
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    assets: list[InstrumentAssetLinkCreate] = Field(
        default_factory=list,
        description=(
            "Optional initial underlying asset relationships; can also be linked afterward."
        ),
    )


class InstrumentUpdate(BaseModel):
    name: OptionalNonEmptyStr = None
    kind: InstrumentKind | None = None
    symbol: OptionalNonEmptyStr = None
    issuer_id: CanonicalId | None = None
    custodian_id: CanonicalId | None = None
    description: OptionalNonEmptyStr = None
    identifiers: dict[str, Any] | None = None
    status: RegistryStatus | None = None
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] | None = None


class InstrumentResponse(BaseModel):
    id: str
    name: str
    kind: str
    symbol: str | None
    issuer_id: str | None
    custodian_id: str | None
    description: str | None
    identifiers: dict[str, Any]
    status: str
    source_id: str | None
    metadata: dict[str, Any]
    assets: list[InstrumentAssetLinkResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# --- Venues ---


class VenueCreate(BaseModel):
    id: CanonicalId | None = None
    name: NonEmptyStr
    venue_type: NonEmptyStr
    mic: OptionalNonEmptyStr = None
    jurisdiction: OptionalNonEmptyStr = None
    website: OptionalNonEmptyStr = None
    timezone: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    operator_issuer_id: CanonicalId | None = None
    identifiers: dict[str, Any] = Field(default_factory=dict)
    status: RegistryStatus = RegistryStatus.ACTIVE
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class VenueUpdate(BaseModel):
    name: OptionalNonEmptyStr = None
    venue_type: OptionalNonEmptyStr = None
    mic: OptionalNonEmptyStr = None
    jurisdiction: OptionalNonEmptyStr = None
    website: OptionalNonEmptyStr = None
    timezone: OptionalNonEmptyStr = None
    description: OptionalNonEmptyStr = None
    operator_issuer_id: CanonicalId | None = None
    identifiers: dict[str, Any] | None = None
    status: RegistryStatus | None = None
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] | None = None


class VenueResponse(BaseModel):
    id: str
    name: str
    venue_type: str
    mic: str | None
    jurisdiction: str | None
    website: str | None
    timezone: str | None
    description: str | None
    operator_issuer_id: str | None
    identifiers: dict[str, Any]
    status: str
    source_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Markets ---


class MarketCreate(BaseModel):
    id: CanonicalId | None = None
    instrument_id: CanonicalId
    venue_id: CanonicalId
    quote_currency: NonEmptyStr
    quote_asset_id: CanonicalId | None = None
    venue_symbol: OptionalNonEmptyStr = None
    market_type: NonEmptyStr = "spot"
    status: RegistryStatus = RegistryStatus.ACTIVE
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class MarketUpdate(BaseModel):
    quote_currency: OptionalNonEmptyStr = None
    quote_asset_id: CanonicalId | None = None
    venue_symbol: OptionalNonEmptyStr = None
    market_type: OptionalNonEmptyStr = None
    status: RegistryStatus | None = None
    source_id: CanonicalId | None = None
    metadata: dict[str, Any] | None = None


class MarketResponse(BaseModel):
    id: str
    instrument_id: str
    venue_id: str
    quote_currency: str
    quote_asset_id: str | None
    venue_symbol: str | None
    market_type: str
    status: str
    source_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
