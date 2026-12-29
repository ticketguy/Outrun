"""Comprehensive tests for Phase 2 autonomous intelligence runtime components."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from outrun.config import Settings
from outrun.discovery import EntityDiscoveryService
from outrun.domain import EvidenceStatus, InformationKind, SubjectType
from outrun.ingestion.base import (
    DiscoveredEntity,
    IngestionAdapter,
    IngestionBatch,
    NormalizedEvent,
    NormalizedObservation,
)
from outrun.native import rolling_zscores, rolling_zscores_py, spread_bps_batch, spread_bps_batch_py
from outrun.reference import populate_reference_universe
from outrun.runtime import IngestionOrchestrator


class _MockMarketAndEventAdapter(IngestionAdapter):
    job_id = "job:test-mock-feed"
    adapter_name = "test_mock_feed"
    source_id = "source:kraken-public-api"
    description = "Deterministic offline adapter for testing orchestrator pipelines."
    interval_seconds = 60
    requires_credentials = False

    def __init__(self, *, price: Decimal = Decimal("50000.00"), fail: bool = False) -> None:
        super().__init__()
        self.price = price
        self.fail = fail

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        if self.fail:
            raise httpx.ConnectError("Simulated upstream outage")
        ts = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        return IngestionBatch(
            observations=[
                NormalizedObservation(
                    subject_type=SubjectType.MARKET,
                    subject_id="market:btc-usd:kraken",
                    metric="last_price",
                    value=self.price,
                    unit="USD",
                    observed_at=ts,
                    evidence_status=EvidenceStatus.OBSERVED,
                    information_kind=InformationKind.OBSERVED_FACT,
                    metadata={"provider": "test"},
                ),
                NormalizedObservation(
                    subject_type=SubjectType.MARKET,
                    subject_id="market:btc-usd:kraken",
                    metric="open_24h",
                    value=Decimal("47500.00"),
                    unit="USD",
                    observed_at=ts,
                ),
                NormalizedObservation(
                    subject_type=SubjectType.MARKET,
                    subject_id="market:btc-usd:coinbase",
                    metric="last_price",
                    value=self.price + Decimal("45.00"),
                    unit="USD",
                    observed_at=ts,
                ),
                NormalizedObservation(
                    subject_type=SubjectType.MARKET,
                    subject_id="market:paxg-usd:kraken",
                    metric="last_price",
                    value=Decimal("3520.50"),
                    unit="USD",
                    observed_at=ts,
                ),
            ],
            events=[
                NormalizedEvent(
                    id="event:test-fed-policy-2026-12",
                    title="Federal Reserve issues FOMC monetary policy statement",
                    category="monetary_policy",
                    summary=(
                        "The Federal Reserve maintained its target range for the federal funds "
                        "rate and noted ongoing inflation and labor market assessment."
                    ),
                    occurred_at=datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc),
                    region="US",
                    severity="high",
                    evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED,
                    information_kind=InformationKind.OBSERVED_FACT,
                    reference_url="https://www.federalreserve.gov/newsevents/pressreleases.htm",
                )
            ],
            discoveries=[
                # Should reconcile cleanly to existing issuer:nvidia-corp via CIK!
                DiscoveredEntity(
                    entity_type="issuer",
                    external_identifier="sec:cik:0001045810",
                    proposed_canonical_id="issuer:sec-0001045810",
                    proposed_name="NVIDIA CORP",
                    identifiers={"cik": "0001045810"},
                ),
                # Should auto-create a brand new currency asset!
                DiscoveredEntity(
                    entity_type="asset",
                    external_identifier="ecb:iso4217:SEK",
                    proposed_canonical_id="asset:sek",
                    proposed_name="Swedish Krona",
                    symbol="SEK",
                    asset_class="currency",
                    identifiers={"iso_4217": "SEK"},
                ),
            ],
            details={"mock": True},
        )


def test_reference_universe_population_is_idempotent(client: TestClient) -> None:
    first = client.post("/api/v1/runtime/seed-reference")
    assert first.status_code == 200
    body1 = first.json()
    assert body1["reference_universe"]["total_created"] > 50
    assert body1["jobs_registered"] >= 9

    # Second run creates zero duplicates
    second = client.post("/api/v1/runtime/seed-reference")
    assert second.status_code == 200
    assert second.json()["reference_universe"]["total_created"] == 0

    # Reference records clearly distinguished from live observations
    status = client.get("/api/v1/runtime/status").json()
    assert status["registry_counts"]["assets"] >= 30
    assert status["registry_counts"]["live_observations"] == 0

    # Credential-gated jobs report credentials_required cleanly
    jobs = {j["id"]: j for j in client.get("/api/v1/runtime/jobs").json()}
    assert jobs["job:fred-macro"]["status"] == "credentials_required"
    assert jobs["job:finnhub-equities"]["status"] == "credentials_required"
    assert jobs["job:kraken-market-ticker"]["status"] == "idle"


def test_orchestrator_dedup_superseding_discovery_and_failure_recovery(
    client: TestClient,
) -> None:
    client.post("/api/v1/runtime/seed-reference")
    session_factory = client.app.state.session_factory
    settings = client.app.state.settings

    with session_factory() as session:
        adapter = _MockMarketAndEventAdapter(price=Decimal("50000.00"))
        orch = IngestionOrchestrator(session, settings, adapters=[adapter])
        orch.sync_jobs()

        # Run 1: ingests observations, discovers entities, processes event via intelligence pipeline
        run1 = orch.execute_job(adapter.job_id)
        assert run1.status == "succeeded"
        assert run1.records_created > 0
        assert run1.events_processed == 1
        assert run1.discoveries_created == 2

        # Run 2 (identical payload): deduplicates without duplicating rows
        run2 = orch.execute_job(adapter.job_id)
        assert run2.status == "succeeded"
        assert run2.records_deduplicated >= 5
        assert run2.events_processed == 0

        # Run 3 (revised price at same observed_at): appends superseding observation
        adapter.price = Decimal("50125.00")
        run3 = orch.execute_job(adapter.job_id)
        assert run3.status == "succeeded"
        assert run3.records_created >= 2

        # Run 4 (provider failure): records failure and backs off without corrupting existing data
        adapter.fail = True
        run4 = orch.execute_job(adapter.job_id)
        assert run4.status == "failed"
        assert "ConnectError" in (run4.error_message or "")

    # Verify discovery reconciliation: NVIDIA matched existing, SEK auto-created
    candidates = client.get("/api/v1/discovery/candidates").json()["items"]
    by_ext = {c["external_identifier"]: c for c in candidates}
    assert by_ext["sec:cik:0001045810"]["resolution_status"] == "matched_existing"
    assert by_ext["sec:cik:0001045810"]["resolved_entity_id"] == "issuer:nvidia-corp"
    assert by_ext["ecb:iso4217:SEK"]["resolution_status"] == "auto_created"
    assert by_ext["ecb:iso4217:SEK"]["resolved_entity_id"] == "asset:sek"

    # Verify event intelligence pipeline generated traceable analysis + hypothesis links
    event_data = client.get("/api/v1/events/event:test-fed-policy-2026-12").json()
    assert len(event_data["entities"]) >= 4
    assert any(e["epistemic_status"] == "hypothesis" for e in event_data["entities"])

    analyses = client.get(
        "/api/v1/intelligence/analyses", params={"analysis_type": "event_impact"}
    ).json()
    assert analyses["total"] >= 1
    assert analyses["items"][0]["trigger_event_id"] == "event:test-fed-policy-2026-12"

    # Verify natural-language queries across all target intents
    q_btc = client.post("/api/v1/intelligence/query", json={"question": "Why is Bitcoin moving?"})
    assert q_btc.status_code == 200
    btc_body = q_btc.json()
    assert btc_body["subject_id"] == "asset:btc"
    assert len(btc_body["verified_facts"]) >= 2
    assert any(h["kind"] == "cross_venue_spread" for h in btc_body["hypotheses"])

    q_gold = client.post(
        "/api/v1/intelligence/query", json={"question": "What is happening with gold?"}
    )
    assert q_gold.status_code == 200
    assert q_gold.json()["subject_id"] == "asset:gold"
    assert len(q_gold.json()["verified_facts"]) >= 1

    # NVIDIA has no Finnhub key configured -> must disclose uncertainty honestly, never fabricate!
    q_nvda = client.post("/api/v1/intelligence/query", json={"question": "Why is NVIDIA moving?"})
    assert q_nvda.status_code == 200
    nvda_body = q_nvda.json()
    assert nvda_body["subject_id"] == "asset:nvidia"
    assert any("OUTRUN_FINNHUB_API_KEY" in u for u in nvda_body["uncertainties"])

    q_unusual = client.post(
        "/api/v1/intelligence/query",
        json={"question": "Which assets are showing unusual activity?"},
    )
    assert q_unusual.status_code == 200
    assert q_unusual.json()["intent"] == "unusual_activity"
    assert len(q_unusual.json()["verified_facts"]) >= 1

    q_event = client.post(
        "/api/v1/intelligence/query",
        json={
            "question": "What could this economic event affect?",
            "event_id": "event:test-fed-policy-2026-12",
        },
    )
    assert q_event.status_code == 200
    assert q_event.json()["intent"] == "event_impact"
    assert len(q_event.json()["hypotheses"]) >= 1

    q_global = client.post(
        "/api/v1/intelligence/query",
        json={"question": "What happened in global markets today?"},
    )
    assert q_global.status_code == 200
    assert q_global.json()["intent"] == "global_markets_overview"
    assert len(q_global.json()["verified_facts"]) >= 3

    # Interactive console UI serves cleanly
    ui_resp = client.get("/")
    assert ui_resp.status_code == 200
    assert "OUTRUN" in ui_resp.text


def test_discovery_flags_ambiguous_matches_for_review(client: TestClient) -> None:
    session_factory = client.app.state.session_factory
    with session_factory() as session:
        populate_reference_universe(session)

    # Create two distinct instruments sharing the same ticker symbol "DUAL"
    client.post(
        "/api/v1/instruments",
        json={
            "id": "instrument:dual:eq",
            "name": "Dual Equity",
            "kind": "equity",
            "symbol": "DUAL",
        },
    )
    client.post(
        "/api/v1/instruments",
        json={
            "id": "instrument:dual:tok",
            "name": "Dual Tokenized",
            "kind": "tokenized_asset",
            "symbol": "DUAL",
        },
    )

    with session_factory() as session:
        assert isinstance(session, Session)
        discovery = EntityDiscoveryService(session)
        outcomes = discovery.process_discoveries(
            [
                DiscoveredEntity(
                    entity_type="instrument",
                    external_identifier="feed:symbol:DUAL",
                    proposed_canonical_id="instrument:dual:unknown",
                    proposed_name="Dual Mystery Feed",
                    symbol="DUAL",
                    instrument_kind="other",
                )
            ],
            source_id="source:kraken-public-api",
        )
        assert len(outcomes) == 1
        assert outcomes[0].resolution_status == "needs_review"
        assert outcomes[0].resolved_entity_id is None
        assert "Ambiguous match" in (outcomes[0].ambiguity_reason or "")
        cand_id = outcomes[0].candidate_id

    # Review and approve via API
    reviewed = client.post(
        f"/api/v1/discovery/candidates/{cand_id}/review",
        json={
            "decision": "approved",
            "resolved_entity_id": "instrument:dual:eq",
            "notes": "Verified against exchange listing.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["resolution_status"] == "approved"
    assert reviewed.json()["resolved_entity_id"] == "instrument:dual:eq"


def test_native_cpp_and_python_numerical_parity() -> None:
    prices = [100.0, 101.0, 100.5, 102.0, 101.5, 105.0, 104.0, 108.0, 107.0, 112.0]
    py_z = rolling_zscores_py(prices, 5)
    nat_z = rolling_zscores(prices, 5)
    assert len(py_z) == len(nat_z)
    for a, b in zip(py_z, nat_z, strict=True):
        assert abs(a - b) < 1e-12

    bids = [100.0, 50000.0, 1.0800]
    asks = [100.1, 50010.0, 1.0802]
    py_s = spread_bps_batch_py(bids, asks)
    nat_s = spread_bps_batch(bids, asks)
    for a, b in zip(py_s, nat_s, strict=True):
        assert abs(a - b) < 1e-12
