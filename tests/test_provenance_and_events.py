"""Tests for append-only observations, bi-temporal queries, provenance, and global events."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient


def _seed_subject_and_sources(client: TestClient) -> None:
    assert (
        client.post(
            "/api/v1/sources",
            json={
                "id": "source:issuer-filing",
                "name": "Issuer Reserve Attestation",
                "source_type": "issuer_filing",
                "reliability_tier": "issuer_reported",
                "default_evidence_status": "issuer_claim",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/sources",
            json={
                "id": "source:onchain-node",
                "name": "Ethereum Archive Node",
                "source_type": "on_chain",
                "reliability_tier": "primary_authoritative",
                "default_evidence_status": "on_chain_evidence",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/assets",
            json={"id": "asset:usdc", "name": "USD Coin", "asset_class": "crypto"},
        ).status_code
        == 201
    )


def test_observation_immutability_provenance_and_bitemporal_history(client: TestClient) -> None:
    _seed_subject_and_sources(client)

    # Record an issuer claim observation
    obs1 = client.post(
        "/api/v1/observations",
        json={
            "id": "observation:usdc-supply-claim-1",
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "metric": "circulating_supply",
            "value": "45000000000.123456789012345678",
            "unit": "USDC",
            "source_id": "source:issuer-filing",
            "observed_at": "2026-01-10T00:00:00Z",
            "received_at": "2026-01-10T01:00:00Z",
            "evidence_status": "issuer_claim",
            "information_kind": "observed_fact",
            "metadata": {"attestation_id": "att-2026-01"},
        },
    )
    assert obs1.status_code == 201
    obs1_data = obs1.json()
    assert Decimal(obs1_data["value"]) == Decimal("45000000000.123456789012345678")
    assert obs1_data["evidence_status"] == "issuer_claim"
    assert obs1_data["source_reliability_tier"] == "issuer_reported"
    assert obs1_data["is_stale"] is True  # historical observation is explicitly flagged stale

    # Record a distinct on-chain evidence observation and a superseding correction later
    obs2 = client.post(
        "/api/v1/observations",
        json={
            "id": "observation:usdc-supply-onchain-1",
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "metric": "circulating_supply",
            "value": "44999998000.000000",
            "unit": "USDC",
            "source_id": "source:onchain-node",
            "observed_at": "2026-01-10T00:00:00Z",
            "received_at": "2026-01-10T00:01:00Z",
            "evidence_status": "on_chain_evidence",
            "information_kind": "observed_fact",
            "metadata": {"block_number": 21500000},
        },
    )
    assert obs2.status_code == 201

    obs3 = client.post(
        "/api/v1/observations",
        json={
            "id": "observation:usdc-supply-claim-2",
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "metric": "circulating_supply",
            "value": "45000000500.000000",
            "unit": "USDC",
            "source_id": "source:issuer-filing",
            "observed_at": "2026-01-10T00:00:00Z",
            "received_at": "2026-01-10T03:00:00Z",
            "evidence_status": "issuer_claim",
            "information_kind": "observed_fact",
            "supersedes_observation_id": "observation:usdc-supply-claim-1",
        },
    )
    assert obs3.status_code == 201
    assert obs3.json()["supersedes_observation_id"] == "observation:usdc-supply-claim-1"

    # Observations cannot be overwritten or deleted
    patch_resp = client.patch(
        "/api/v1/observations/observation:usdc-supply-claim-1", json={}
    )
    assert patch_resp.status_code == 405
    assert client.delete("/api/v1/observations/observation:usdc-supply-claim-1").status_code == 405
    assert (
        client.post(
            "/api/v1/observations",
            json={
                "id": "observation:usdc-supply-claim-1",
                "subject_type": "asset",
                "subject_id": "asset:usdc",
                "metric": "circulating_supply",
                "value": "1",
                "source_id": "source:issuer-filing",
                "observed_at": "2026-01-10T00:00:00Z",
            },
        ).status_code
        == 409
    )

    # Bi-temporal query: what did Outrun know at 01:30Z? (obs1 + obs2, NOT obs3)
    as_of_early = client.get(
        "/api/v1/observations",
        params={
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "as_of_received_at": "2026-01-10T01:30:00Z",
        },
    )
    assert as_of_early.status_code == 200
    assert {item["id"] for item in as_of_early.json()["items"]} == {
        "observation:usdc-supply-claim-1",
        "observation:usdc-supply-onchain-1",
    }

    # Latest-only query across all received time returns latest per source (obs3 + obs2)
    latest = client.get(
        "/api/v1/observations",
        params={
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "latest_only": "true",
        },
    )
    assert latest.status_code == 200
    assert {item["id"] for item in latest.json()["items"]} == {
        "observation:usdc-supply-claim-2",
        "observation:usdc-supply-onchain-1",
    }

    # Filter specifically for on_chain_evidence vs issuer_claim
    onchain_only = client.get(
        "/api/v1/observations",
        params={"evidence_status": "on_chain_evidence"},
    )
    assert onchain_only.status_code == 200
    assert [o["id"] for o in onchain_only.json()["items"]] == ["observation:usdc-supply-onchain-1"]


def test_observation_validation_rejects_naive_timestamps_and_missing_subjects(
    client: TestClient,
) -> None:
    _seed_subject_and_sources(client)

    naive = client.post(
        "/api/v1/observations",
        json={
            "subject_type": "asset",
            "subject_id": "asset:usdc",
            "metric": "price",
            "value": "1.0",
            "source_id": "source:onchain-node",
            "observed_at": "2026-01-10T00:00:00",
        },
    )
    assert naive.status_code == 422

    missing_subject = client.post(
        "/api/v1/observations",
        json={
            "subject_type": "asset",
            "subject_id": "asset:does-not-exist",
            "metric": "price",
            "value": "1.0",
            "source_id": "source:onchain-node",
            "observed_at": "2026-01-10T00:00:00Z",
        },
    )
    assert missing_subject.status_code == 422
    assert missing_subject.json()["error"]["code"] == "reference_not_found"


def test_global_events_require_sources_and_preserve_epistemic_links(client: TestClient) -> None:
    _seed_subject_and_sources(client)

    # Unsourced event rejected
    unsourced = client.post(
        "/api/v1/events",
        json={
            "id": "event:unsourced",
            "title": "Unsourced Rumor",
            "category": "geopolitics",
            "summary": "No source provided.",
            "occurred_at": "2026-02-01T12:00:00Z",
            "sources": [],
        },
    )
    assert unsourced.status_code == 422

    # Valid sourced event
    created = client.post(
        "/api/v1/events",
        json={
            "id": "event:stablecoin-regulation-bill",
            "title": "Stablecoin Reserve Disclosure Rule Published",
            "category": "regulatory",
            "summary": "Regulators published updated reserve disclosure requirements.",
            "occurred_at": "2026-02-01T14:00:00Z",
            "region": "US",
            "severity": "medium",
            "sources": [
                {
                    "source_id": "source:issuer-filing",
                    "excerpt": "Summary of compliance timeline.",
                }
            ],
        },
    )
    assert created.status_code == 201
    assert len(created.json()["sources"]) == 1

    # Link entity afterward with explicit hypothesis epistemic status
    link = client.post(
        "/api/v1/events/event:stablecoin-regulation-bill/entities",
        json={
            "entity_type": "asset",
            "entity_id": "asset:usdc",
            "relationship_type": "hypothesized_transmission",
            "epistemic_status": "hypothesis",
            "confidence": "0.6500",
            "notes": "Could increase institutional adoption; unverified causal effect.",
        },
    )
    assert link.status_code == 201
    assert link.json()["epistemic_status"] == "hypothesis"

    # Query events linked to asset:usdc
    filtered = client.get(
        "/api/v1/events",
        params={"entity_type": "asset", "entity_id": "asset:usdc"},
    )
    assert filtered.status_code == 200
    assert [e["id"] for e in filtered.json()["items"]] == ["event:stablecoin-regulation-bill"]
