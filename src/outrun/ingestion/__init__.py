"""External data ingestion adapters and registry."""

from .base import (
    DiscoveredEntity,
    IngestionAdapter,
    IngestionBatch,
    NormalizedEvent,
    NormalizedObservation,
    RateLimiter,
    retry_with_backoff,
)
from .central_bank_rss import EcbPressEventsAdapter, FedPressEventsAdapter
from .coinbase import CoinbaseSpotAdapter
from .credentialed import FinnhubEquityAdapter, FredMacroAdapter
from .ecb_fx import EcbFxAdapter
from .kraken import KrakenMarketAdapter
from .sec_edgar import SecEdgarDiscoveryAdapter
from .us_treasury import UsTreasuryRatesAdapter


def build_default_adapters() -> list[IngestionAdapter]:
    """Return the default ordered list of Phase 2 source adapters."""

    return [
        KrakenMarketAdapter(),
        CoinbaseSpotAdapter(),
        EcbFxAdapter(),
        UsTreasuryRatesAdapter(),
        FedPressEventsAdapter(),
        EcbPressEventsAdapter(),
        SecEdgarDiscoveryAdapter(),
        FredMacroAdapter(),
        FinnhubEquityAdapter(),
    ]


__all__ = [
    "CoinbaseSpotAdapter",
    "DiscoveredEntity",
    "EcbFxAdapter",
    "EcbPressEventsAdapter",
    "FedPressEventsAdapter",
    "FinnhubEquityAdapter",
    "FredMacroAdapter",
    "IngestionAdapter",
    "IngestionBatch",
    "KrakenMarketAdapter",
    "NormalizedEvent",
    "NormalizedObservation",
    "RateLimiter",
    "SecEdgarDiscoveryAdapter",
    "UsTreasuryRatesAdapter",
    "build_default_adapters",
    "retry_with_backoff",
]
