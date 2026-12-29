# Outrun Phase 1 Architecture & Engineering Decisions

This document explains the core architectural choices implemented in Phase 1 and how they establish a durable foundation for Phases 2–7.

## 1. Unified Intelligence Foundation (UMIN + Global Events)

Outrun models market structure and real-world developments inside one shared relational schema rather than two disconnected services:

```
DataSource (provenance root)
   ├── Issuer / Custodian
   │      ├── issues ──▶ Asset (canonical economic entity)
   │      ├── issues / custodies ──▶ Instrument (tradable financial product)
   │      └── operates ──▶ Venue (exchange, DEX, OTC)
   │
   ├── Instrument ◀── InstrumentAsset (many-to-many with role & weight) ──▶ Asset
   ├── Market (Instrument + Venue + Quote Currency [+ optional Quote Asset])
   │
   ├── Observation (append-only, bi-temporal measurement/assertion on any canonical entity)
   └── Event ──▶ EventSource (required provenance)
            └──▶ EventEntity (explicit relationship_type + epistemic_status to any registry entity)
```

## 2. Key Engineering Decisions

### Canonical Identity Is Decoupled from Tickers
- Every entity has a canonical string identifier (`id`), e.g. `asset:nvidia`, `instrument:nvda:nasdaq:equity`, `market:nvda:nasdaq`, `venue:nasdaq`.
- `instruments.symbol` and `markets.venue_symbol` are indexed attributes, **never** unique keys or canonical primary keys. Two distinct instruments (e.g., an ETF and a tokenized claim) can share a symbol without colliding.
- External standards (ISIN, CUSIP, FIGI, LEI, CIK, MIC, smart contract addresses) live in structured `identifiers` JSONB maps and dedicated optional fields like `venues.mic`.

### Explicit Separation of Assets, Instruments, Issuers, Venues, and Markets
- **Asset**: the underlying economic entity (`asset:nvidia`, `asset:gold`, `asset:btc`).
- **Instrument**: a financial product giving exposure to **one or more** assets via the `instrument_assets` join table (supporting baskets, ETFs, synthetics, tokenized collateralized products, and derivatives) with explicit `relationship_role` (`underlying`, `collateral`, `reference`, `component`, `quote`) and optional `weight`.
- **Issuer / Custodian**: separated so an instrument's issuer and custodian (`issuer_id`, `custodian_id`) can differ from the underlying asset's issuer (essential for ETFs, wrapped tokens, and tokenized real-world assets).
- **Venue**: execution/trading location (`venue:nasdaq`, `venue:uniswap-v3-ethereum`).
- **Market**: a specific `(instrument_id, venue_id, quote_currency, market_type)` listing.

### Append-Only, Bi-Temporal Observations
- `observations` has no `PATCH`, `PUT`, or `DELETE` API routes. History is never silently overwritten.
- Every observation stores both `observed_at` (when the source observed the fact) and `received_at` (when Outrun ingested it), normalized strictly to UTC. Naive timestamps are rejected with HTTP 422.
- Corrections append a new record pointing to the prior record via `supersedes_observation_id`.
- Queries support `as_of_received_at` to inspect **what Outrun knew at any historical point in time**, as well as `latest_only=true`.
- Every returned observation explicitly computes `observation_age_seconds` and `is_stale`, and preserves `is_test_fixture` so stale or synthetic data is never presented as live market data.
- Financial values use `ExactDecimal` (`NUMERIC(38, 18)` on PostgreSQL) to prevent floating-point drift across both equities and 18-decimal on-chain tokens.

### Epistemic & Provenance Rigor
- `evidence_status` distinguishes `observed`, `issuer_claim`, `on_chain_evidence`, `independently_verified`, `estimated`, `disputed`, and `unverified`.
- `information_kind` distinguishes `observed_fact`, `estimate`, `hypothesis`, and `analytical_conclusion`.
- `events` require at least one registered `data_sources` link via `event_sources`.
- `event_entities` links global events to canonical financial entities with explicit `relationship_type` (`subject`, `mentioned`, `potential_exposure`, `observed_reaction`, `hypothesized_transmission`) and `epistemic_status`, preventing headlines from being treated as automatic proof of causation.

### Read-Only Intelligence Boundary
- Phase 1 exposes only intelligence registry, provenance, observation, event, and search capabilities. No order routing, signing, wallet, or trade execution logic exists.

## 3. Technology Stack
- **Python 3.11+ / FastAPI**: typed async-capable HTTP API with automatic OpenAPI (`/openapi.json`, `/docs`, `/redoc`).
- **SQLAlchemy 2.0 + psycopg 3**: PostgreSQL-first persistence using native `JSONB`, `TIMESTAMPTZ`, and `NUMERIC(38, 18)` while remaining testable on SQLite for fast unit runs.
- **Alembic**: deterministic schema migrations with explicit constraint naming conventions.
- **Pydantic v2 + pydantic-settings**: strict request/response validation and 12-factor environment configuration (`OUTRUN_*`).
- **Structured JSON Logging**: request ID middleware (`X-Request-ID`) and JSON logs ready for log aggregation.

## 4. Compatibility with Phases 2–7
- **Phase 2 (Data Ingestion)**: ingestion adapters will register themselves as `data_sources`, map provider symbols via `identifiers`, and append `observations` and `events` through `RegistryService` and `IntelligenceService` without changing core tables.
- **Phase 3 (Market Intelligence)**: quotes, trades, order-book snapshots, funding rates, and spread analytics attach cleanly to `markets.id` and `instruments.id`.
- **Phase 4 (Global Event Intelligence)**: entity extraction, transmission graphs, and historical event comparisons build directly on `events`, `event_sources`, and `event_entities`.
- **Phase 5–7 (Intelligence Engine, Access Layer, Advanced Analytics)**: research workflows, MCP tools, SDKs, and UI clients can query the unified `/api/v1/assets/{id}/intelligence`, `/api/v1/markets/{id}/context`, `/api/v1/observations`, `/api/v1/events`, and `/api/v1/search` foundation directly.
