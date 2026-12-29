"""Ingestion adapter contracts, rate limiting, retry/backoff, and normalized DTOs."""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeVar

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind, SubjectType

logger = logging.getLogger("outrun.ingestion")

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class NormalizedObservation:
    """Provider-normalized observation ready for deduplication and append-only storage."""

    subject_type: SubjectType
    subject_id: str
    metric: str
    value: Decimal
    observed_at: datetime
    unit: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    information_kind: InformationKind = InformationKind.OBSERVED_FACT
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class NormalizedEvent:
    """Provider-normalized real-world event ready for storage and event-intelligence analysis."""

    id: str
    title: str
    category: str
    summary: str
    occurred_at: datetime
    region: str | None = None
    severity: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.OBSERVED
    information_kind: InformationKind = InformationKind.OBSERVED_FACT
    reference_url: str | None = None
    excerpt: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DiscoveredEntity:
    """Entity or relationship candidate observed in an incoming external feed."""

    entity_type: str  # asset, instrument, issuer, venue, market
    external_identifier: str
    proposed_canonical_id: str
    proposed_name: str
    symbol: str | None = None
    asset_class: str | None = None
    instrument_kind: str | None = None
    issuer_type: str | None = None
    jurisdiction: str | None = None
    identifiers: dict[str, Any] = field(default_factory=dict)
    linked_asset_ids: tuple[str, ...] = ()
    issuer_id: str | None = None
    venue_id: str | None = None
    instrument_id: str | None = None
    quote_currency: str | None = None
    quote_asset_id: str | None = None
    venue_symbol: str | None = None
    market_type: str | None = None
    auto_create_allowed: bool = True
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class IngestionBatch:
    """Normalized records returned by a single adapter execution."""

    observations: list[NormalizedObservation] = field(default_factory=list)
    events: list[NormalizedEvent] = field(default_factory=list)
    discoveries: list[DiscoveredEntity] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def total_fetched(self) -> int:
        return len(self.observations) + len(self.events) + len(self.discoveries)


class RateLimiter:
    """Simple thread-safe minimum-interval rate limiter for polite external API polling."""

    def __init__(self, min_interval_seconds: float) -> None:
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self._lock = threading.Lock()
        self._last_call = 0.0

    def acquire(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self.min_interval_seconds:
                time.sleep(self.min_interval_seconds - elapsed)
            self._last_call = time.monotonic()


def retry_with_backoff(
    operation: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay_seconds: float = 0.5,
    max_delay_seconds: float = 4.0,
    rate_limiter: RateLimiter | None = None,
) -> T:
    """Execute an external HTTP call with rate limiting and exponential backoff retries."""

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        if rate_limiter is not None:
            rate_limiter.acquire()
        try:
            return operation()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            retriable = status_code == 429 or status_code >= 500
            last_exc = exc
            if not retriable or attempt == max_attempts:
                raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt == max_attempts:
                raise

        delay = min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))
        logger.warning(
            "adapter_retry",
            extra={"attempt": attempt, "max_attempts": max_attempts, "delay_s": delay},
        )
        time.sleep(delay)

    assert last_exc is not None  # pragma: no cover
    raise last_exc


class IngestionAdapter(ABC):
    """Abstract base class for pluggable external market and economic data providers."""

    job_id: str
    adapter_name: str
    source_id: str
    description: str
    interval_seconds: int = 300
    requires_credentials: bool = False
    min_request_interval_seconds: float = 0.25

    def __init__(self) -> None:
        self.rate_limiter = RateLimiter(self.min_request_interval_seconds)

    def is_configured(self, settings: Settings) -> bool:
        """Return True if all required credentials for this adapter are present."""

        return not self.requires_credentials

    def build_http_client(self, settings: Settings) -> httpx.Client:
        return httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.http_user_agent},
            follow_redirects=True,
        )

    @abstractmethod
    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        """Retrieve and normalize records from the external source."""
