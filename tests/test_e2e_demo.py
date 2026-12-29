"""End-to-end Phase 1 demonstration test using clearly marked test fixtures."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from outrun.demo import run_demo


def test_phase_1_end_to_end_nvidia_and_macro_event_fixture_demo(client: TestClient) -> None:
    result = run_demo(client)

    # 1-5: Canonical registry separation & linkage
    assert result["issuer"]["id"] == "issuer:nvidia-corp"
    assert result["asset"]["id"] == "asset:nvidia"
    assert result["asset"]["asset_class"] == "equity"
    assert result["instrument"]["id"] == "instrument:nvda:nasdaq:equity"
    assert result["instrument"]["id"] != result["asset"]["id"]
    assert result["instrument_asset_link"]["asset_id"] == "asset:nvidia"
    assert result["instrument_asset_link"]["relationship_role"] == "underlying"
    assert result["venue"]["id"] == "venue:nasdaq"
    assert result["venue"]["mic"] == "XNAS"
    assert result["market"]["id"] == "market:nvda:nasdaq"
    assert result["market"]["instrument_id"] == "instrument:nvda:nasdaq:equity"
    assert result["market"]["venue_id"] == "venue:nasdaq"

    # 6-7: Sourced fixture price observation retains full provenance
    obs = result["observation"]
    assert obs["subject_type"] == "market"
    assert obs["subject_id"] == "market:nvda:nasdaq"
    assert obs["metric"] == "reference_price"
    assert Decimal(obs["value"]) == Decimal("145.25")
    assert obs["unit"] == "USD"
    assert obs["source_id"] == "source:fixture-nasdaq-reference"
    assert obs["is_test_fixture"] is True
    assert obs["evidence_status"] == "observed"
    assert obs["information_kind"] == "observed_fact"

    # 8: Complete relationship and observation via market context and asset intelligence APIs
    market_ctx = result["market_context"]
    assert market_ctx["market"]["id"] == "market:nvda:nasdaq"
    assert market_ctx["venue"]["id"] == "venue:nasdaq"
    assert market_ctx["instrument"]["id"] == "instrument:nvda:nasdaq:equity"
    assert [a["id"] for a in market_ctx["underlying_assets"]] == ["asset:nvidia"]
    assert [o["id"] for o in market_ctx["observations"]] == [
        "observation:fixture-nvda-price-2026-01-15"
    ]
    assert [e["id"] for e in market_ctx["linked_events"]] == [
        "event:fixture-fomc-rate-hold-2026-01"
    ]

    asset_intel = result["asset_intelligence"]
    assert asset_intel["asset"]["id"] == "asset:nvidia"
    assert asset_intel["issuer"]["id"] == "issuer:nvidia-corp"
    assert [i["id"] for i in asset_intel["instruments"]] == ["instrument:nvda:nasdaq:equity"]
    assert [m["id"] for m in asset_intel["markets"]] == ["market:nvda:nasdaq"]
    assert [v["id"] for v in asset_intel["venues"]] == ["venue:nasdaq"]
    assert len(asset_intel["observations"]) == 1
    assert len(asset_intel["linked_events"]) == 1
    event_link = asset_intel["linked_events"][0]["entities"][0]
    assert event_link["relationship_type"] == "potential_exposure"
    assert event_link["epistemic_status"] == "hypothesis"

    # Re-running the demo against the same DB is idempotent
    second_run = run_demo(client)
    assert second_run["market_context"]["market"]["id"] == "market:nvda:nasdaq"


def test_demo_cli_in_process_execution(capsys) -> None:
    import json

    from outrun.demo import main

    exit_code = main([])
    assert exit_code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["asset"]["id"] == "asset:nvidia"
    assert payload["market_context"]["observations"][0]["is_test_fixture"] is True
