"""U.S. Department of the Treasury Fiscal Data API adapter for sovereign yields."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind, SubjectType

from .base import IngestionAdapter, IngestionBatch, NormalizedObservation, retry_with_backoff

TREASURY_RATES_URL = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
    "v2/accounting/od/avg_interest_rates"
)

TREASURY_ASSET_MAP: dict[str, str] = {
    "Treasury Bills": "asset:us-treasury-bills",
    "Treasury Notes": "asset:us-treasury-notes",
    "Treasury Bonds": "asset:us-treasury-bonds",
    "Treasury Inflation-Protected Securities (TIPS)": "asset:us-treasury-tips",
}


class UsTreasuryRatesAdapter(IngestionAdapter):
    job_id = "job:us-treasury-rates"
    adapter_name = "us_treasury_fiscal_data"
    source_id = "source:us-treasury-fiscal-data"
    description = (
        "Ingests official average interest rates on U.S. marketable Treasury securities "
        "(Bills, Notes, Bonds, TIPS) from the U.S. Treasury Fiscal Data API."
    )
    interval_seconds = 3600
    requires_credentials = False
    min_request_interval_seconds = 0.5

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:

            def _get_rates() -> list[dict]:
                resp = http.get(
                    TREASURY_RATES_URL,
                    params={"sort": "-record_date", "page[size]": "40"},
                )
                resp.raise_for_status()
                return resp.json().get("data", [])

            rows = retry_with_backoff(_get_rates, rate_limiter=self.rate_limiter)
            seen_pairs: set[tuple[str, str]] = set()
            for row in rows:
                desc = row.get("security_desc", "")
                asset_id = TREASURY_ASSET_MAP.get(desc)
                rate_str = row.get("avg_interest_rate_amt")
                record_date = row.get("record_date")
                if not asset_id or not rate_str or not record_date:
                    continue
                key = (asset_id, record_date)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)

                observed_at = datetime.strptime(record_date, "%Y-%m-%d").replace(
                    hour=21, minute=0, tzinfo=timezone.utc
                )
                batch.observations.append(
                    NormalizedObservation(
                        subject_type=SubjectType.ASSET,
                        subject_id=asset_id,
                        metric="avg_interest_rate",
                        value=Decimal(str(rate_str)),
                        unit="percent",
                        observed_at=observed_at,
                        evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED,
                        information_kind=InformationKind.OBSERVED_FACT,
                        metadata={
                            "provider": "us_treasury_fiscal_data",
                            "security_desc": desc,
                            "security_type_desc": row.get("security_type_desc"),
                            "record_date": record_date,
                            "source_url": TREASURY_RATES_URL,
                        },
                    )
                )

            batch.details = {
                "rows_examined": len(rows),
                "rates_normalized": len(batch.observations),
            }
            return batch
        finally:
            if owns_client:
                http.close()
