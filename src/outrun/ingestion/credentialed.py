"""Optional credential-gated authoritative adapters (FRED REST API & Finnhub equities).

When the corresponding environment variable (`OUTRUN_FRED_API_KEY` or
`OUTRUN_FINNHUB_API_KEY`) is not set, these adapters cleanly report
`credentials_required` without failing or fabricating data.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind, SubjectType

from .base import IngestionAdapter, IngestionBatch, NormalizedObservation, retry_with_backoff

FRED_SERIES_MAP: list[tuple[str, str, str, str]] = [
    ("DFF", "asset:us-fed-funds-rate", "policy_rate", "percent"),
    ("DGS10", "asset:us-10y-treasury", "yield_10y", "percent"),
    ("CPIAUCSL", "asset:us-cpi", "cpi_index", "index_1982_84_100"),
    ("DCOILWTICO", "asset:wti-crude", "spot_price", "USD/barrel"),
    ("SP500", "asset:sp500", "index_level", "points"),
    ("VIXCLS", "asset:vix", "volatility_index", "points"),
]

FINNHUB_EQUITY_MAP: list[tuple[str, str]] = [
    ("NVDA", "market:nvda:nasdaq"),
    ("AAPL", "market:aapl:nasdaq"),
    ("MSFT", "market:msft:nasdaq"),
    ("JPM", "market:jpm:nyse"),
    ("XOM", "market:xom:nyse"),
]


class FredMacroAdapter(IngestionAdapter):
    job_id = "job:fred-macro"
    adapter_name = "fred_macro_api"
    source_id = "source:fred-api"
    description = (
        "Ingests authoritative U.S. macro & market series (DFF, DGS10, CPI, WTI, S&P 500, VIX) "
        "from the official FRED REST API (requires OUTRUN_FRED_API_KEY)."
    )
    interval_seconds = 3600
    requires_credentials = True
    min_request_interval_seconds = 0.5

    def is_configured(self, settings: Settings) -> bool:
        return bool(settings.fred_api_key and settings.fred_api_key.get_secret_value().strip())

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        if not self.is_configured(settings):
            raise RuntimeError("OUTRUN_FRED_API_KEY is not configured")
        api_key = settings.fred_api_key.get_secret_value().strip()  # type: ignore[union-attr]
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:
            for series_id, asset_id, metric, unit in FRED_SERIES_MAP:

                def _get_series(sid: str = series_id) -> list[dict]:
                    resp = http.get(
                        "https://api.stlouisfed.org/fred/series/observations",
                        params={
                            "series_id": sid,
                            "api_key": api_key,
                            "file_type": "json",
                            "sort_order": "desc",
                            "limit": "5",
                        },
                    )
                    resp.raise_for_status()
                    return resp.json().get("observations", [])

                rows = retry_with_backoff(_get_series, rate_limiter=self.rate_limiter)
                for row in rows:
                    raw_val = row.get("value")
                    obs_date = row.get("date")
                    if not raw_val or raw_val == "." or not obs_date:
                        continue
                    observed_at = datetime.strptime(obs_date, "%Y-%m-%d").replace(
                        hour=21, minute=0, tzinfo=timezone.utc
                    )
                    batch.observations.append(
                        NormalizedObservation(
                            subject_type=SubjectType.ASSET,
                            subject_id=asset_id,
                            metric=metric,
                            value=Decimal(str(raw_val)),
                            unit=unit,
                            observed_at=observed_at,
                            evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED,
                            information_kind=InformationKind.OBSERVED_FACT,
                            metadata={"provider": "fred", "series_id": series_id},
                        )
                    )
            batch.details = {"series_polled": [s[0] for s in FRED_SERIES_MAP]}
            return batch
        finally:
            if owns_client:
                http.close()


class FinnhubEquityAdapter(IngestionAdapter):
    job_id = "job:finnhub-equities"
    adapter_name = "finnhub_equities_api"
    source_id = "source:finnhub-api"
    description = (
        "Ingests live U.S. equity quotes (NVDA, AAPL, MSFT, JPM, XOM) from the official "
        "Finnhub REST API (requires OUTRUN_FINNHUB_API_KEY)."
    )
    interval_seconds = 120
    requires_credentials = True
    min_request_interval_seconds = 0.5

    def is_configured(self, settings: Settings) -> bool:
        return bool(
            settings.finnhub_api_key and settings.finnhub_api_key.get_secret_value().strip()
        )

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        if not self.is_configured(settings):
            raise RuntimeError("OUTRUN_FINNHUB_API_KEY is not configured")
        api_key = settings.finnhub_api_key.get_secret_value().strip()  # type: ignore[union-attr]
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:
            for symbol, market_id in FINNHUB_EQUITY_MAP:

                def _get_quote(sym: str = symbol) -> dict:
                    resp = http.get(
                        "https://finnhub.io/api/v1/quote",
                        params={"symbol": sym},
                        headers={"X-Finnhub-Token": api_key},
                    )
                    resp.raise_for_status()
                    return resp.json()

                data = retry_with_backoff(_get_quote, rate_limiter=self.rate_limiter)
                current = data.get("c")
                ts = data.get("t")
                if not current or current <= 0:
                    continue
                observed_at = (
                    datetime.fromtimestamp(int(ts), tz=timezone.utc)
                    if ts
                    else datetime.now(timezone.utc)
                )
                meta = {"provider": "finnhub", "symbol": symbol}
                batch.observations.append(
                    NormalizedObservation(
                        subject_type=SubjectType.MARKET,
                        subject_id=market_id,
                        metric="last_price",
                        value=Decimal(str(current)),
                        unit="USD",
                        observed_at=observed_at,
                        evidence_status=EvidenceStatus.OBSERVED,
                        information_kind=InformationKind.OBSERVED_FACT,
                        metadata=meta,
                    )
                )
                if data.get("pc"):
                    batch.observations.append(
                        NormalizedObservation(
                            subject_type=SubjectType.MARKET,
                            subject_id=market_id,
                            metric="prev_close",
                            value=Decimal(str(data["pc"])),
                            unit="USD",
                            observed_at=observed_at,
                            evidence_status=EvidenceStatus.OBSERVED,
                            information_kind=InformationKind.OBSERVED_FACT,
                            metadata=meta,
                        )
                    )
            batch.details = {"symbols_polled": [s[0] for s in FINNHUB_EQUITY_MAP]}
            return batch
        finally:
            if owns_client:
                http.close()
