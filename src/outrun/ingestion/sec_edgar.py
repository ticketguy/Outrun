"""Official U.S. SEC EDGAR company registry adapter for issuer/equity discovery."""

from __future__ import annotations

import re

import httpx

from outrun.config import Settings

from .base import DiscoveredEntity, IngestionAdapter, IngestionBatch, retry_with_backoff

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

# Representative large-cap US equities to reconcile & discover automatically from SEC EDGAR
# (includes both already-catalogued names for reconciliation and uncatalogued names for discovery).
SEC_WATCH_TICKERS = (
    "NVDA",
    "AAPL",
    "MSFT",
    "META",
    "TSLA",
    "AVGO",
    "AMD",
    "BRK-B",
)


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:48]


class SecEdgarDiscoveryAdapter(IngestionAdapter):
    job_id = "job:sec-edgar-discovery"
    adapter_name = "sec_edgar_company_registry"
    source_id = "source:sec-edgar"
    description = (
        "Queries official SEC EDGAR company_tickers.json to reconcile CIK identifiers "
        "and automatically discover notable U.S. equity issuers and instruments."
    )
    interval_seconds = 86400
    requires_credentials = False
    min_request_interval_seconds = 1.0

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:

            def _get_tickers() -> dict:
                resp = http.get(SEC_COMPANY_TICKERS_URL)
                resp.raise_for_status()
                return resp.json()

            raw = retry_with_backoff(_get_tickers, rate_limiter=self.rate_limiter)
            matched = 0
            for entry in raw.values():
                ticker = str(entry.get("ticker", "")).upper()
                if ticker not in SEC_WATCH_TICKERS:
                    continue
                matched += 1
                cik = str(entry.get("cik_str", "")).zfill(10)
                title = str(entry.get("title", ticker)).strip()
                slug = _slugify(ticker)

                issuer_id = f"issuer:sec-{cik}"
                asset_id = f"asset:equity-{slug}"
                instrument_id = f"instrument:{slug}:us:equity"

                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="issuer",
                        external_identifier=f"sec:cik:{cik}",
                        proposed_canonical_id=issuer_id,
                        proposed_name=title,
                        issuer_type="corporation",
                        jurisdiction="US",
                        identifiers={"cik": cik, "sec_ticker": ticker},
                        auto_create_allowed=True,
                        evidence={
                            "provider": "sec_edgar",
                            "cik": cik,
                            "ticker": ticker,
                            "title": title,
                            "source_url": SEC_COMPANY_TICKERS_URL,
                        },
                    )
                )
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="asset",
                        external_identifier=f"sec:equity:{cik}:{ticker}",
                        proposed_canonical_id=asset_id,
                        proposed_name=title,
                        symbol=ticker,
                        asset_class="equity",
                        issuer_id=issuer_id,
                        identifiers={"cik": cik, "primary_ticker": ticker},
                        auto_create_allowed=True,
                        evidence={
                            "provider": "sec_edgar",
                            "cik": cik,
                            "ticker": ticker,
                            "source_url": SEC_COMPANY_TICKERS_URL,
                        },
                    )
                )
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="instrument",
                        external_identifier=f"sec:instrument:{cik}:{ticker}",
                        proposed_canonical_id=instrument_id,
                        proposed_name=f"{title} Common Stock ({ticker})",
                        symbol=ticker,
                        instrument_kind="equity",
                        issuer_id=issuer_id,
                        linked_asset_ids=(asset_id,),
                        identifiers={"cik": cik, "ticker": ticker},
                        auto_create_allowed=True,
                        evidence={
                            "provider": "sec_edgar",
                            "cik": cik,
                            "ticker": ticker,
                            "source_url": SEC_COMPANY_TICKERS_URL,
                        },
                    )
                )

            batch.details = {
                "total_sec_entries": len(raw),
                "watch_tickers_matched": matched,
                "discoveries_emitted": len(batch.discoveries),
            }
            return batch
        finally:
            if owns_client:
                http.close()
