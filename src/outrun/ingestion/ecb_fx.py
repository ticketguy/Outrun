"""European Central Bank official Euro FX reference rate XML adapter."""

from __future__ import annotations

import xml.etree.ElementTree as ET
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

ECB_FX_XML_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

ECB_CORE_MARKETS: dict[str, str] = {
    "USD": "market:eur-usd:ecb",
    "GBP": "market:eur-gbp:ecb",
    "JPY": "market:eur-jpy:ecb",
    "CHF": "market:eur-chf:ecb",
}

# Additional official ECB currencies to automatically discover if absent.
ECB_DISCOVERY_CURRENCIES: dict[str, str] = {
    "SEK": "Swedish Krona",
    "NOK": "Norwegian Krone",
    "PLN": "Polish Zloty",
    "MXN": "Mexican Peso",
    "BRL": "Brazilian Real",
    "INR": "Indian Rupee",
    "ZAR": "South African Rand",
}


class EcbFxAdapter(IngestionAdapter):
    job_id = "job:ecb-fx-reference"
    adapter_name = "ecb_fx_reference"
    source_id = "source:ecb-fx-reference"
    description = (
        "Ingests official daily Euro FX reference rates from the European Central Bank "
        "and discovers additional official ISO-4217 currencies."
    )
    interval_seconds = 3600
    requires_credentials = False
    min_request_interval_seconds = 1.0

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:

            def _get_xml() -> str:
                resp = http.get(ECB_FX_XML_URL)
                resp.raise_for_status()
                return resp.text

            xml_text = retry_with_backoff(_get_xml, rate_limiter=self.rate_limiter)
            root = ET.fromstring(xml_text)

            rate_date_str: str | None = None
            rates: dict[str, Decimal] = {}
            for elem in root.iter():
                tag = elem.tag.rsplit("}", 1)[-1]
                if tag != "Cube":
                    continue
                if "time" in elem.attrib:
                    rate_date_str = elem.attrib["time"]
                elif "currency" in elem.attrib and "rate" in elem.attrib:
                    rates[elem.attrib["currency"].upper()] = Decimal(elem.attrib["rate"])

            if rate_date_str:
                # ECB reference rates are published at ~16:00 CET (~15:00 UTC).
                observed_at = datetime.strptime(rate_date_str, "%Y-%m-%d").replace(
                    hour=15, minute=0, tzinfo=timezone.utc
                )
            else:
                observed_at = datetime.now(timezone.utc)

            for currency_code, market_id in ECB_CORE_MARKETS.items():
                rate = rates.get(currency_code)
                if rate is None:
                    continue
                batch.observations.append(
                    NormalizedObservation(
                        subject_type=SubjectType.MARKET,
                        subject_id=market_id,
                        metric="fx_reference_rate",
                        value=rate,
                        unit=f"{currency_code}/EUR",
                        observed_at=observed_at,
                        evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED,
                        information_kind=InformationKind.OBSERVED_FACT,
                        metadata={
                            "provider": "ecb",
                            "base_currency": "EUR",
                            "quote_currency": currency_code,
                            "reference_date": rate_date_str,
                            "source_url": ECB_FX_XML_URL,
                        },
                    )
                )

            # Discover additional official ECB currencies automatically.
            for currency_code, full_name in ECB_DISCOVERY_CURRENCIES.items():
                if currency_code not in rates:
                    continue
                slug = currency_code.lower()
                batch.discoveries.append(
                    DiscoveredEntity(
                        entity_type="asset",
                        external_identifier=f"ecb:iso4217:{currency_code}",
                        proposed_canonical_id=f"asset:{slug}",
                        proposed_name=full_name,
                        symbol=currency_code,
                        asset_class="currency",
                        identifiers={"iso_4217": currency_code},
                        auto_create_allowed=True,
                        evidence={
                            "provider": "ecb",
                            "reference_date": rate_date_str,
                            "eur_rate": str(rates[currency_code]),
                            "source_url": ECB_FX_XML_URL,
                        },
                    )
                )

            batch.details = {
                "reference_date": rate_date_str,
                "currencies_in_feed": len(rates),
                "core_rates_recorded": len(batch.observations),
            }
            return batch
        finally:
            if owns_client:
                http.close()
