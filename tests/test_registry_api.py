"""API tests for health, OpenAPI spec, canonical registry entities, relationships, and search."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_openapi_specification(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert "X-Request-ID" in health.headers

    v1_health = client.get("/api/v1/health")
    assert v1_health.status_code == 200
    assert v1_health.json()["status"] == "ok"

    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    paths = spec.json()["paths"]
    assert "/api/v1/assets" in paths
    assert "/api/v1/instruments/{instrument_id}/assets" in paths
    assert "/api/v1/observations" in paths
    assert "/api/v1/events" in paths
    assert "/api/v1/search" in paths

    docs = client.get("/docs")
    assert docs.status_code == 200


def test_asset_crud_filtering_and_error_handling(client: TestClient) -> None:
    # Create asset
    created = client.post(
        "/api/v1/assets",
        json={
            "id": "asset:bitcoin",
            "name": "Bitcoin",
            "asset_class": "crypto",
            "description": "Decentralized digital currency.",
            "identifiers": {"bip44": 0},
        },
    )
    assert created.status_code == 201
    assert created.json()["id"] == "asset:bitcoin"
    assert created.json()["asset_class"] == "crypto"

    # Duplicate canonical ID rejected with consistent error envelope
    dup = client.post(
        "/api/v1/assets",
        json={"id": "asset:bitcoin", "name": "Bitcoin Dup", "asset_class": "crypto"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "conflict"
    assert dup.json()["error"]["request_id"] is not None

    # Invalid reference rejected
    bad_ref = client.post(
        "/api/v1/assets",
        json={
            "id": "asset:orphan-issuer",
            "name": "Orphan",
            "asset_class": "equity",
            "issuer_id": "issuer:does-not-exist",
        },
    )
    assert bad_ref.status_code == 422
    assert bad_ref.json()["error"]["code"] == "reference_not_found"

    # Update asset
    updated = client.patch(
        "/api/v1/assets/asset:bitcoin",
        json={"description": "Canonical Bitcoin network asset.", "status": "active"},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Canonical Bitcoin network asset."

    # Create second asset to test filtering and pagination
    client.post(
        "/api/v1/assets",
        json={"id": "asset:gold", "name": "Gold", "asset_class": "commodity"},
    )

    listed_crypto = client.get("/api/v1/assets", params={"asset_class": "crypto"})
    assert listed_crypto.status_code == 200
    assert listed_crypto.json()["total"] == 1
    assert listed_crypto.json()["items"][0]["id"] == "asset:bitcoin"

    paged = client.get("/api/v1/assets", params={"limit": 1, "offset": 0})
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert len(paged.json()["items"]) == 1
    assert paged.json()["has_more"] is True

    # Missing asset -> 404
    missing = client.get("/api/v1/assets/asset:unknown")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_multi_asset_instrument_and_non_unique_tickers(client: TestClient) -> None:
    # Register two distinct assets
    assert (
        client.post(
            "/api/v1/assets",
            json={"id": "asset:gold", "name": "Gold", "asset_class": "commodity"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/assets",
            json={"id": "asset:silver", "name": "Silver", "asset_class": "commodity"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/issuers",
            json={
                "id": "issuer:metals-trust",
                "name": "Metals Trust ETF Issuer",
                "issuer_type": "fund",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/issuers",
            json={
                "id": "issuer:vault-custodian",
                "name": "Vault Custodian Ltd",
                "issuer_type": "custodian",
            },
        ).status_code
        == 201
    )

    # Register an instrument initially linked to Gold, with distinct issuer & custodian
    etf = client.post(
        "/api/v1/instruments",
        json={
            "id": "instrument:precious-basket:etf",
            "name": "Precious Metals Basket ETF",
            "kind": "etf",
            "symbol": "PMB",
            "issuer_id": "issuer:metals-trust",
            "custodian_id": "issuer:vault-custodian",
            "assets": [
                {
                    "asset_id": "asset:gold",
                    "relationship_role": "underlying",
                    "weight": "0.7000",
                }
            ],
        },
    )
    assert etf.status_code == 201
    assert len(etf.json()["assets"]) == 1

    # Link second underlying asset (Silver) via linking endpoint
    silver_link = client.post(
        "/api/v1/instruments/instrument:precious-basket:etf/assets",
        json={
            "asset_id": "asset:silver",
            "relationship_role": "underlying",
            "weight": "0.3000",
        },
    )
    assert silver_link.status_code == 201
    assert silver_link.json()["asset_name"] == "Silver"

    # Duplicate link rejected
    dup_link = client.post(
        "/api/v1/instruments/instrument:precious-basket:etf/assets",
        json={"asset_id": "asset:silver", "relationship_role": "underlying"},
    )
    assert dup_link.status_code == 409

    # Register another instrument with the SAME ticker symbol "PMB"
    # to confirm canonical identity does not depend on ticker symbols alone.
    tokenized = client.post(
        "/api/v1/instruments",
        json={
            "id": "instrument:pmb:tokenized",
            "name": "Tokenized PMB Claim",
            "kind": "tokenized_asset",
            "symbol": "PMB",
            "assets": [{"asset_id": "asset:gold", "relationship_role": "collateral"}],
        },
    )
    assert tokenized.status_code == 201

    by_asset = client.get("/api/v1/instruments", params={"asset_id": "asset:silver"})
    assert by_asset.status_code == 200
    assert by_asset.json()["total"] == 1
    assert by_asset.json()["items"][0]["id"] == "instrument:precious-basket:etf"

    # Unlink asset cleanly
    del_resp = client.delete(
        "/api/v1/instruments/instrument:precious-basket:etf/assets/asset:silver"
    )
    assert del_resp.status_code == 204
    links_after = client.get("/api/v1/instruments/instrument:precious-basket:etf/assets").json()
    assert [link["asset_id"] for link in links_after] == ["asset:gold"]


def test_venues_markets_and_cross_registry_search(client: TestClient) -> None:
    client.post(
        "/api/v1/assets",
        json={"id": "asset:eth", "name": "Ethereum", "asset_class": "crypto"},
    )
    client.post(
        "/api/v1/assets",
        json={"id": "asset:usd", "name": "US Dollar", "asset_class": "currency"},
    )
    client.post(
        "/api/v1/instruments",
        json={
            "id": "instrument:eth:spot",
            "name": "Ethereum Spot",
            "kind": "spot",
            "symbol": "ETH",
            "assets": [{"asset_id": "asset:eth", "relationship_role": "underlying"}],
        },
    )
    venue = client.post(
        "/api/v1/venues",
        json={
            "id": "venue:coinbase-exchange",
            "name": "Coinbase Exchange",
            "venue_type": "exchange",
            "jurisdiction": "US",
        },
    )
    assert venue.status_code == 201

    market = client.post(
        "/api/v1/markets",
        json={
            "id": "market:eth-usd:coinbase",
            "instrument_id": "instrument:eth:spot",
            "venue_id": "venue:coinbase-exchange",
            "quote_currency": "USD",
            "quote_asset_id": "asset:usd",
            "venue_symbol": "ETH-USD",
            "market_type": "spot",
        },
    )
    assert market.status_code == 201

    # Duplicate instrument+venue+quote+market_type rejected
    dup_market = client.post(
        "/api/v1/markets",
        json={
            "id": "market:eth-usd:coinbase-dup",
            "instrument_id": "instrument:eth:spot",
            "venue_id": "venue:coinbase-exchange",
            "quote_currency": "USD",
            "market_type": "spot",
        },
    )
    assert dup_market.status_code == 409

    # Filter markets by underlying asset_id
    markets_for_eth = client.get("/api/v1/markets", params={"asset_id": "asset:eth"})
    assert markets_for_eth.status_code == 200
    assert [m["id"] for m in markets_for_eth.json()["items"]] == ["market:eth-usd:coinbase"]

    # Cross-registry search finds asset, instrument, and market
    search = client.get("/api/v1/search", params={"q": "ETH"})
    assert search.status_code == 200
    found_types = {hit["entity_type"] for hit in search.json()["items"]}
    assert {"asset", "instrument", "market"}.issubset(found_types)

    # Search restricted to specific entity_types
    only_markets = client.get(
        "/api/v1/search", params={"q": "ETH", "entity_types": ["market"]}
    )
    assert only_markets.status_code == 200
    assert [hit["id"] for hit in only_markets.json()["items"]] == ["market:eth-usd:coinbase"]

    # Invalid entity_type returns 422
    bad_search = client.get(
        "/api/v1/search", params={"q": "ETH", "entity_types": ["not_a_type"]}
    )
    assert bad_search.status_code == 422
