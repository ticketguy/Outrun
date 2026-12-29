"""Coinbase public spot price adapter enabling cross-venue spread analysis."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind, SubjectType

from .base import IngestionAdapter, IngestionBatch, NormalizedObservation, retry_with_backoff

COINBASE_SPOT_PAIRS: list[tuple[str, str, str]] = [
    ("BTC-USD", "market:btc-usd:coinbase", "USD"),
    ("ETH-USD", "market:eth-usd:coinbase", "USD"),
    ("SOL-USD", "market:sol-usd:coinbase", "USD"),
]


class CoinbaseSpotAdapter(IngestionAdapter):
    job_id = "job:coinbase-spot"
    adapter_name = "coinbase_public_spot"
    source_id = "source:coinbase-public-api"
    description = (
        "Polls Coinbase public spot prices for BTC-USD, ETH-USD, and SOL-USD "
        "to provide multi-venue market coverage alongside Kraken."
    )
    interval_seconds = 60
    requires_credentials = False
    min_request_interval_seconds = 0.25

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        polled: list[str] = []
        try:
            for pair, market_id, quote_unit in COINBASE_SPOT_PAIRS:
                url = f"https://api.coinbase.com/v2/prices/{pair}/spot"

                def _get_spot(target_url: str = url) -> dict:
                    resp = http.get(target_url)
                    resp.raise_for_status()
                    return resp.json().get("data", {})

                data = retry_with_backoff(_get_spot, rate_limiter=self.rate_limiter)
                amount = data.get("amount")
                if amount is None:
                    continue
                polled.append(pair)
                batch.observations.append(
                    NormalizedObservation(
                        subject_type=SubjectType.MARKET,
                        subject_id=market_id,
                        metric="last_price",
                        value=Decimal(str(amount)),
                        unit=quote_unit,
                        observed_at=datetime.now(timezone.utc),
                        evidence_status=EvidenceStatus.OBSERVED,
                        information_kind=InformationKind.OBSERVED_FACT,
                        metadata={
                            "provider": "coinbase",
                            "provider_pair": pair,
                            "endpoint": url,
                        },
                    )
                )

            batch.details = {"pairs_polled": polled}
            return batch
        finally:
            if owns_client:
                http.close()
