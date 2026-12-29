"""Core domain entities and controlled vocabularies.

These types deliberately separate economic assets, tradable instruments,
issuers, venues, and markets. Provider-specific identifiers belong in source
adapters or external identifier maps, not in canonical identity fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any


def _required(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _aware_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


class AssetClass(StrEnum):
    EQUITY = "equity"
    CRYPTO = "crypto"
    COMMODITY = "commodity"
    CURRENCY = "currency"
    INDEX = "index"
    DEBT = "debt"
    OTHER = "other"


class InstrumentKind(StrEnum):
    EQUITY = "equity"
    TOKENIZED_ASSET = "tokenized_asset"
    SPOT = "spot"
    ETF = "etf"
    FUTURE = "future"
    OPTION = "option"
    PERPETUAL = "perpetual"
    CFD = "cfd"
    SYNTHETIC = "synthetic"
    OTHER = "other"


class IssuerType(StrEnum):
    CORPORATION = "corporation"
    SOVEREIGN = "sovereign"
    CENTRAL_BANK = "central_bank"
    FUND = "fund"
    SPV = "spv"
    PROTOCOL = "protocol"
    DAO = "dao"
    CUSTODIAN = "custodian"
    INSTITUTION = "institution"
    OTHER = "other"


class VenueType(StrEnum):
    EXCHANGE = "exchange"
    DEX = "dex"
    OTC = "otc"
    DARK_POOL = "dark_pool"
    BROKER = "broker"
    CLEARINGHOUSE = "clearinghouse"
    OTHER = "other"


class SourceType(StrEnum):
    EXCHANGE_FEED = "exchange_feed"
    MARKET_DATA_VENDOR = "market_data_vendor"
    ISSUER_FILING = "issuer_filing"
    ON_CHAIN = "on_chain"
    CENTRAL_BANK = "central_bank"
    GOVERNMENT_AGENCY = "government_agency"
    NEWS_WIRE = "news_wire"
    RESEARCH_PROVIDER = "research_provider"
    TEST_FIXTURE = "test_fixture"
    OTHER = "other"


class ReliabilityTier(StrEnum):
    PRIMARY_AUTHORITATIVE = "primary_authoritative"
    SECONDARY_AGGREGATOR = "secondary_aggregator"
    ISSUER_REPORTED = "issuer_reported"
    COMMUNITY_OR_UNVERIFIED = "community_or_unverified"
    TEST_FIXTURE = "test_fixture"


class EvidenceStatus(StrEnum):
    """Distinguishes provenance and verification level of observations and events."""

    OBSERVED = "observed"
    ISSUER_CLAIM = "issuer_claim"
    ON_CHAIN_EVIDENCE = "on_chain_evidence"
    INDEPENDENTLY_VERIFIED = "independently_verified"
    ESTIMATED = "estimated"
    DISPUTED = "disputed"
    UNVERIFIED = "unverified"


class InformationKind(StrEnum):
    """Explicitly separates observed facts from estimates, hypotheses, and conclusions."""

    OBSERVED_FACT = "observed_fact"
    ESTIMATE = "estimate"
    HYPOTHESIS = "hypothesis"
    ANALYTICAL_CONCLUSION = "analytical_conclusion"


class SubjectType(StrEnum):
    """Canonical registry entity types that can be the subject of observations or event links."""

    ASSET = "asset"
    INSTRUMENT = "instrument"
    ISSUER = "issuer"
    VENUE = "venue"
    MARKET = "market"
    EVENT = "event"


class InstrumentAssetRole(StrEnum):
    UNDERLYING = "underlying"
    COLLATERAL = "collateral"
    REFERENCE = "reference"
    COMPONENT = "component"
    QUOTE = "quote"


class EventEntityRelationship(StrEnum):
    """Explicitly distinguishes mentions/exposure from observed reactions and hypotheses."""

    SUBJECT = "subject"
    MENTIONED = "mentioned"
    POTENTIAL_EXPOSURE = "potential_exposure"
    OBSERVED_REACTION = "observed_reaction"
    HYPOTHESIZED_TRANSMISSION = "hypothesized_transmission"


class RegistryStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    HALTED = "halted"
    DELISTED = "delisted"
    DEPRECATED = "deprecated"


@dataclass(frozen=True, slots=True)
class Issuer:
    """An organization, sovereign, protocol, or custodian issuing or backing assets/instruments."""

    id: str
    name: str
    issuer_type: IssuerType = IssuerType.CORPORATION
    jurisdiction: str | None = None

    def __post_init__(self) -> None:
        _required(self.id, "issuer id")
        _required(self.name, "issuer name")
        if not isinstance(self.issuer_type, IssuerType):
            raise ValueError("issuer_type must be an IssuerType")
        if self.jurisdiction is not None:
            _required(self.jurisdiction, "jurisdiction")


@dataclass(frozen=True, slots=True)
class DataSource:
    """A traceable origin of registry metadata, market observations, or global events."""

    id: str
    name: str
    source_type: SourceType
    reliability_tier: ReliabilityTier = ReliabilityTier.SECONDARY_AGGREGATOR

    def __post_init__(self) -> None:
        _required(self.id, "source id")
        _required(self.name, "source name")
        if not isinstance(self.source_type, SourceType):
            raise ValueError("source_type must be a SourceType")
        if not isinstance(self.reliability_tier, ReliabilityTier):
            raise ValueError("reliability_tier must be a ReliabilityTier")


@dataclass(frozen=True, slots=True)
class Asset:
    """An underlying economic entity, not a particular trading product."""

    id: str
    name: str
    asset_class: AssetClass

    def __post_init__(self) -> None:
        _required(self.id, "asset id")
        _required(self.name, "asset name")
        if not isinstance(self.asset_class, AssetClass):
            raise ValueError("asset_class must be an AssetClass")


@dataclass(frozen=True, slots=True)
class Instrument:
    """A financial product representing exposure to one or more assets."""

    id: str
    name: str
    kind: InstrumentKind
    asset_ids: tuple[str, ...]
    symbol: str | None = None

    def __post_init__(self) -> None:
        _required(self.id, "instrument id")
        _required(self.name, "instrument name")
        if not isinstance(self.kind, InstrumentKind):
            raise ValueError("kind must be an InstrumentKind")
        if not self.asset_ids:
            raise ValueError("an instrument must reference at least one asset")
        if len(set(self.asset_ids)) != len(self.asset_ids):
            raise ValueError("instrument asset_ids must be unique")
        for asset_id in self.asset_ids:
            _required(asset_id, "asset id")
        if self.symbol is not None:
            _required(self.symbol, "symbol")


@dataclass(frozen=True, slots=True)
class Venue:
    """A trading or execution venue."""

    id: str
    name: str
    venue_type: str

    def __post_init__(self) -> None:
        _required(self.id, "venue id")
        _required(self.name, "venue name")
        _required(self.venue_type, "venue_type")


@dataclass(frozen=True, slots=True)
class Market:
    """A specific instrument's market on a specific venue."""

    id: str
    instrument_id: str
    venue_id: str
    quote_currency: str

    def __post_init__(self) -> None:
        _required(self.id, "market id")
        _required(self.instrument_id, "instrument_id")
        _required(self.venue_id, "venue_id")
        _required(self.quote_currency, "quote_currency")


@dataclass(frozen=True, slots=True)
class Observation:
    """A sourced measurement or assertion about a canonical entity."""

    id: str
    subject_id: str
    metric: str
    value: Decimal
    source_id: str
    observed_at: datetime
    received_at: datetime
    unit: str | None = None
    evidence_status: str = EvidenceStatus.OBSERVED.value
    metadata: dict[str, Any] | None = None
    subject_type: SubjectType | None = None
    information_kind: InformationKind = InformationKind.OBSERVED_FACT

    def __post_init__(self) -> None:
        for field_name in ("id", "subject_id", "metric", "source_id", "evidence_status"):
            _required(getattr(self, field_name), field_name)
        if not isinstance(self.value, Decimal):
            raise ValueError("observation value must be Decimal")
        if not self.value.is_finite():
            raise ValueError("observation value must be finite")
        object.__setattr__(self, "observed_at", _aware_utc(self.observed_at, "observed_at"))
        object.__setattr__(self, "received_at", _aware_utc(self.received_at, "received_at"))
        if self.unit is not None:
            _required(self.unit, "unit")
        if self.subject_type is not None and not isinstance(self.subject_type, SubjectType):
            raise ValueError("subject_type must be a SubjectType")
        if not isinstance(self.information_kind, InformationKind):
            raise ValueError("information_kind must be an InformationKind")


@dataclass(frozen=True, slots=True)
class Event:
    """A time-indexed real-world development with traceable source context."""

    id: str
    title: str
    category: str
    occurred_at: datetime
    summary: str
    source_ids: tuple[str, ...]
    evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    information_kind: InformationKind = InformationKind.OBSERVED_FACT

    def __post_init__(self) -> None:
        for field_name in ("id", "title", "category", "summary"):
            _required(getattr(self, field_name), field_name)
        object.__setattr__(self, "occurred_at", _aware_utc(self.occurred_at, "occurred_at"))
        if not self.source_ids:
            raise ValueError("an event must have at least one source")
        for source_id in self.source_ids:
            _required(source_id, "source id")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise ValueError("evidence_status must be an EvidenceStatus")
        if not isinstance(self.information_kind, InformationKind):
            raise ValueError("information_kind must be an InformationKind")
