"""End-to-end Phase 1 demonstration using clearly identified test fixtures.

Every observation and event recorded here is explicitly flagged as a test fixture
(`is_test_fixture=True`) sourced from `test_fixture` data sources. Nothing in this
module claims to represent live market conditions.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import httpx

from outrun.config import Settings
from outrun.db import Base, build_engine
from outrun.main import create_app


def _post_or_get(
    client: httpx.Client,
    path: str,
    payload: dict[str, Any],
    *,
    resource_id: str,
) -> dict[str, Any]:
    """POST a fixture record, or fetch it if the demo was previously run against the same DB."""

    response = client.post(path, json=payload)
    if response.status_code == 201:
        return response.json()
    if response.status_code == 409:
        existing = client.get(f"{path}/{resource_id}")
        existing.raise_for_status()
        return existing.json()
    response.raise_for_status()
    return response.json()


def run_demo(client: httpx.Client, api_prefix: str = "/api/v1") -> dict[str, Any]:
    """Execute the full Phase 1 canonical registry + observation + global event walkthrough."""

    # 0. Register clearly identified test-fixture data sources.
    market_source = _post_or_get(
        client,
        f"{api_prefix}/sources",
        {
            "id": "source:fixture-nasdaq-reference",
            "name": "Fixture NASDAQ Reference Feed (Test Fixture)",
            "source_type": "test_fixture",
            "publisher": "Outrun Test Suite",
            "description": (
                "Synthetic test fixture source for Phase 1 demonstration; not live data."
            ),
            "reliability_tier": "test_fixture",
            "default_evidence_status": "observed",
            "metadata": {"fixture": True, "live": False},
        },
        resource_id="source:fixture-nasdaq-reference",
    )

    econ_source = _post_or_get(
        client,
        f"{api_prefix}/sources",
        {
            "id": "source:fixture-central-bank-bulletin",
            "name": "Fixture Central Bank Policy Bulletin (Test Fixture)",
            "source_type": "test_fixture",
            "publisher": "Outrun Test Suite",
            "description": "Synthetic macroeconomic event fixture source; not a live release.",
            "reliability_tier": "test_fixture",
            "default_evidence_status": "observed",
            "metadata": {"fixture": True, "live": False},
        },
        resource_id="source:fixture-central-bank-bulletin",
    )

    # 1. Register NVIDIA Corporation as an issuer and NVIDIA as a canonical asset.
    issuer = _post_or_get(
        client,
        f"{api_prefix}/issuers",
        {
            "id": "issuer:nvidia-corp",
            "name": "NVIDIA Corporation",
            "legal_name": "NVIDIA Corporation",
            "issuer_type": "corporation",
            "jurisdiction": "US",
            "identifiers": {"cik": "0001045810"},
            "source_id": market_source["id"],
            "metadata": {"fixture": True},
        },
        resource_id="issuer:nvidia-corp",
    )

    asset = _post_or_get(
        client,
        f"{api_prefix}/assets",
        {
            "id": "asset:nvidia",
            "name": "NVIDIA",
            "asset_class": "equity",
            "issuer_id": issuer["id"],
            "description": "Canonical economic equity asset for NVIDIA Corporation (test fixture).",
            "source_id": market_source["id"],
            "metadata": {"fixture": True},
        },
        resource_id="asset:nvidia",
    )

    # 2. Register NVIDIA's NASDAQ equity instrument (distinct from the underlying asset).
    instrument = _post_or_get(
        client,
        f"{api_prefix}/instruments",
        {
            "id": "instrument:nvda:nasdaq:equity",
            "name": "NVIDIA Common Stock (NASDAQ)",
            "kind": "equity",
            "symbol": "NVDA",
            "issuer_id": issuer["id"],
            "identifiers": {"exchange_symbol": "NVDA"},
            "source_id": market_source["id"],
            "metadata": {"fixture": True},
        },
        resource_id="instrument:nvda:nasdaq:equity",
    )

    # 3. Explicitly associate the instrument with the underlying NVIDIA asset.
    link_resp = client.post(
        f"{api_prefix}/instruments/{instrument['id']}/assets",
        json={
            "asset_id": asset["id"],
            "relationship_role": "underlying",
            "weight": "1.0",
            "notes": "1:1 common equity exposure to canonical NVIDIA asset (test fixture).",
        },
    )
    if link_resp.status_code == 201:
        instrument_asset_link = link_resp.json()
    elif link_resp.status_code == 409:
        links = client.get(f"{api_prefix}/instruments/{instrument['id']}/assets")
        links.raise_for_status()
        instrument_asset_link = next(
            item for item in links.json() if item["asset_id"] == asset["id"]
        )
    else:
        link_resp.raise_for_status()
        instrument_asset_link = link_resp.json()

    # 4. Register NASDAQ as a trading venue.
    venue = _post_or_get(
        client,
        f"{api_prefix}/venues",
        {
            "id": "venue:nasdaq",
            "name": "NASDAQ Stock Market",
            "venue_type": "exchange",
            "mic": "XNAS",
            "jurisdiction": "US",
            "timezone": "America/New_York",
            "source_id": market_source["id"],
            "metadata": {"fixture": True},
        },
        resource_id="venue:nasdaq",
    )

    # 5. Create the corresponding market linking instrument and venue.
    market = _post_or_get(
        client,
        f"{api_prefix}/markets",
        {
            "id": "market:nvda:nasdaq",
            "instrument_id": instrument["id"],
            "venue_id": venue["id"],
            "quote_currency": "USD",
            "venue_symbol": "NVDA",
            "market_type": "equity",
            "source_id": market_source["id"],
            "metadata": {"fixture": True},
        },
        resource_id="market:nvda:nasdaq",
    )

    # 6 & 7. Record a clearly flagged test-fixture sourced price observation on the market.
    observation = _post_or_get(
        client,
        f"{api_prefix}/observations",
        {
            "id": "observation:fixture-nvda-price-2026-01-15",
            "subject_type": "market",
            "subject_id": market["id"],
            "metric": "reference_price",
            "value": "145.2500",
            "unit": "USD",
            "source_id": market_source["id"],
            "observed_at": "2026-01-15T15:30:00Z",
            "received_at": "2026-01-15T15:30:01Z",
            "evidence_status": "observed",
            "information_kind": "observed_fact",
            "is_test_fixture": True,
            "metadata": {
                "fixture_notice": "Illustrative test fixture value, not a live market quote.",
                "provider_symbol": "NVDA",
            },
        },
        resource_id="observation:fixture-nvda-price-2026-01-15",
    )

    # Record a sourced global economic event (test fixture) with a non-causal hypothesis link.
    global_event = _post_or_get(
        client,
        f"{api_prefix}/events",
        {
            "id": "event:fixture-fomc-rate-hold-2026-01",
            "title": "Fixture FOMC Policy Rate Decision (Test Fixture)",
            "category": "monetary_policy",
            "summary": (
                "Illustrative test fixture macroeconomic event: central bank held its benchmark "
                "policy rate unchanged and highlighted inflation and growth uncertainty."
            ),
            "occurred_at": "2026-01-28T19:00:00Z",
            "recorded_at": "2026-01-28T19:00:05Z",
            "region": "US",
            "severity": "high",
            "evidence_status": "observed",
            "information_kind": "observed_fact",
            "is_test_fixture": True,
            "sources": [
                {
                    "source_id": econ_source["id"],
                    "excerpt": "Test fixture policy statement summary.",
                    "cited_at": "2026-01-28T19:00:05Z",
                }
            ],
            "entities": [
                {
                    "entity_type": "asset",
                    "entity_id": asset["id"],
                    "relationship_type": "potential_exposure",
                    "epistemic_status": "hypothesis",
                    "confidence": "0.5000",
                    "notes": (
                        "Interest-rate expectations may affect long-duration equity valuations; "
                        "recorded explicitly as a hypothesis, not proven causation."
                    ),
                }
            ],
            "metadata": {"fixture": True, "policy_rate_bps_change": 0},
        },
        resource_id="event:fixture-fomc-rate-hold-2026-01",
    )

    # 8. Retrieve complete relationship graphs and observations through the API.
    market_context_resp = client.get(f"{api_prefix}/markets/{market['id']}/context")
    market_context_resp.raise_for_status()
    market_context = market_context_resp.json()

    asset_intel_resp = client.get(f"{api_prefix}/assets/{asset['id']}/intelligence")
    asset_intel_resp.raise_for_status()
    asset_intelligence = asset_intel_resp.json()

    return {
        "sources": [market_source, econ_source],
        "issuer": issuer,
        "asset": asset,
        "instrument": instrument,
        "instrument_asset_link": instrument_asset_link,
        "venue": venue,
        "market": market,
        "observation": observation,
        "global_event": global_event,
        "market_context": market_context,
        "asset_intelligence": asset_intelligence,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Outrun Phase 1 end-to-end fixture demonstration."
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Target an already-running Outrun API (e.g. http://localhost:8000). "
        "When omitted, runs in-process against a temporary in-memory database.",
    )
    args = parser.parse_args(argv)

    if args.base_url:
        with httpx.Client(base_url=args.base_url, timeout=15.0) as client:
            result = run_demo(client)
    else:
        from fastapi.testclient import TestClient

        settings = Settings(
            _env_file=None,
            database_url="sqlite:///:memory:",
            environment="test",
            log_level="WARNING",
            worker_enabled=False,
            auto_seed_reference=False,
        )
        engine = build_engine(settings.resolve_database_url())
        Base.metadata.create_all(engine)
        app = create_app(settings=settings, engine=engine)
        with TestClient(app) as client:
            result = run_demo(client)
        engine.dispose()

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
