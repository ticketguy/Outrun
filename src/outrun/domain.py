"""Core domain entities.

These types deliberately separate economic assets, tradable instruments,
venues, and markets. Provider-specific identifiers belong in source adapters,
not in canonical identity fields.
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
    evidence_status: str = "observed"
    metadata: dict[str, Any] | None = None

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


@dataclass(frozen=True, slots=True)
class Event:
    """A time-indexed real-world development with traceable source context."""

    id: str
    title: str
    category: str
    occurred_at: datetime
    summary: str
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for field_name in ("id", "title", "category", "summary"):
            _required(getattr(self, field_name), field_name)
        object.__setattr__(self, "occurred_at", _aware_utc(self.occurred_at, "occurred_at"))
        if not self.source_ids:
            raise ValueError("an event must have at least one source")
        for source_id in self.source_ids:
            _required(source_id, "source id")
