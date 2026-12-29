"""Kraken public market data adapter (spot crypto, tokenized gold, and EUR/USD)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind, SubjectType

from .base import (
    DiscoveredEntity,
    IngestionAdapter,
    IngestionBatch,
    NormalizedObservation,
    retry_with_backoff,
)

KRAKEN_TICKER_URL = "https://api.kraken.com/0/public/Ticker"
KRAKEN_PAIRS_URL = "https://api.kraken.com/0/public/AssetPairs"

# Maps Kraken canonical response pair keys to Outrun canonical market IDs and quote units.
KRAKEN_MARKET_MAP: dict[str, tuple[str, str, str]] = {
    "XXBTZUSD": ("market:btc-usd:kraken", "USD", "BTC"),
    "XETHZUSD": ("market:eth-usd:kraken", "USD", "ETH"),
    "SOLUSD": ("market:sol-usd:kraken", "USD", "SOL"),
    "PAXGUSD": ("market:paxg-usd:kraken", "USD", "PAXG"),
    "ZEURZUSD": ("market:eur-usd:kraken", "USD", "EUR"),
}

# Selected Kraken pairs to inspect for automatic discovery if not yet in registry.
DISCOVERY_PAIR_ALLOWLIST = ("ADAUSD", "LINKUSD", "AVAXUSD")


class KrakenMarketAdapter(IngestionAdapter):
    job_id = "job:kraken-market-ticker"
    adapter_name = "kraken_public_market"
    source_id = "source:kraken-public-api"
    description = (
        "Polls Kraken public spot market data for BTC, ETH, SOL, PAXG (tokenized gold), "
        "and EUR/USD, and discovers selected additional USD spot markets."
    )
    interval_seconds = 60
    requires_credentials = False
    min_request_interval_seconds = 0.5

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:
            pairs_param = ",".join(["XBTUSD", "ETHUSD", "SOLUSD", "PAXGUSD", "EURUSD"])

            def _get_ticker() -> dict:
                resp = http.get(KRAKEN_TICKER_URL, params={"pair": pairs_param})
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("error"):
                    raise RuntimeError(f"Kraken API error: {payload['error']}")
                return payload.get("result", {})

            result = retry_with_backoff(_get_ticker, rate_limiter=self.rate_limiter)
            observed_at = datetime.now(timezone.utc)

            for pair_key, ticker in result.items():
                mapped = KRAKEN_MARKET_MAP.get(pair_key)
                if mapped is None:
                    continue
                market_id, quote_unit, base_unit = mapped
                meta = {
                    "provider": "kraken",
                    "provider_pair": pair_key,
                    "endpoint": KRAKEN_TICKER_URL,
                }

                # Kraken ticker fields: c=[last, lot], b=[bid, ...], a=[ask, ...],
                # v=[vol_today, vol_24h], o=today_open
                metrics = [
                    ("last_price", ticker["c"][0], quote_unit),
                    ("bid_price", ticker["b"][0], quote_unit),
                    ("ask_price", ticker["a"][0], quote_unit),
                    ("open_24h", ticker["o"], quote_unit),
                    ("volume_24h", ticker["v"][1], base_unit),
                ]
                for metric_name, raw_val, unit in metrics:
                    batch.observations.append(
                        NormalizedObservation(
                            subject_type=SubjectType.MARKET,
                            subject_id=market_id,
                            metric=metric_name,
                            value=Decimal(str(raw_val)),
                            unit=unit,
                            observed_at=observed_at,
                            evidence_status=EvidenceStatus.OBSERVED,
                            information_kind=InformationKind.OBSERVED_FACT,
                            metadata=meta,
                        )
                    )

            # Lightweight automatic discovery for additional Kraken USD spot pairs.
            def _get_pairs() -> dict:
                resp = http.get(
                    KRAKEN_PAIRS_URL, params={"pair": ",".join(DISCOVERY_PAIR_ALLOWLIST)}
                )
                resp.raise_for_status()
                payload = resp.json()
                return payload.get("result", {}) if not payload.get("error") else {}

            discovered_pairs = retry_with_backoff(_get_pairs, rate_limiter=self.rate_limiter)
            for pair_key, info in discovered_pairs.items():
                wsname = info.get("wsname") or pair_key
                if "/" not in wsname:
                    continue
                base_sym, quote_sym = wsname.split("/", 1)
                if quote_sym != "USD":
                    continue
                slug = base_sym.lower()
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="asset",
                        external_identifier=f"kraken:asset:{info.get('base', base_sym)}",
                        proposed_canonical_id=f"asset:{slug}",
                        proposed_name=base_sym,
                        symbol=base_sym,
                        asset_class="crypto",
                        identifiers={
                            "symbol": base_sym,
                            "kraken_asset": info.get("base", base_sym),
                        },
                        auto_create_allowed=True,
                        evidence={
                            "provider": "kraken",
                            "pair": pair_key,
                            "wsname": wsname,
                            "observed_at": observed_at.isoformat(),
                        },
                    )
                )
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="instrument",
                        external_identifier=f"kraken:instrument:{slug}:spot",
                        proposed_canonical_id=f"instrument:{slug}:spot",
                        proposed_name=f"{base_sym} Spot",
                        symbol=base_sym,
                        instrument_kind="spot",
                        linked_asset_ids=(f"asset:{slug}",),
                        auto_create_allowed=True,
                        evidence={"provider": "kraken", "wsname": wsname},
                    )
                )
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="market",
                        external_identifier=f"kraken:pair:{pair_key}",
                        proposed_canonical_id=f"market:{slug}-usd:kraken",
                        proposed_name=f"{wsname} (Kraken)",
                        instrument_id=f"instrument:{slug}:spot",
                        venue_id="venue:kraken",
                        quote_currency="USD",
                        quote_asset_id="asset:usd",
                        venue_symbol=pair_key,
                        market_type="spot",
                        auto_create_allowed=True,
                        evidence={"provider": "kraken", "pair": pair_key, "wsname": wsname},
                    )
                )

            batch.details = {
                "pairs_polled": list(result.keys()),
                "discovered_pairs": list(discovered_pairs.keys()),
            }
            return batch
        finally:
            if owns_client:
                http.close()
