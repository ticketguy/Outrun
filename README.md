# Outrun

Outrun is a global financial and event intelligence platform that unites two capabilities on one shared, evidence-based foundation:

- **Universal Market Intelligence Network (UMIN):** a canonical, instrument-agnostic registry of assets, instruments, issuers, custodians, venues, markets, and their relationships.
- **Global Financial & Event Intelligence:** time-indexed real-world macroeconomic, monetary, political, geopolitical, regulatory, and corporate events linked to canonical financial entities with explicit provenance and epistemic status.

Phase 1 delivers the core backend, PostgreSQL persistence and migrations, provenance-first API, automated test suite, and an end-to-end test-fixture demonstration.

## Engineering principles

1. **Asset, instrument, venue, and market are distinct entities.**
2. **Canonical identities never depend on ticker symbols alone.**
3. **An instrument may relate to multiple underlying assets** (e.g., ETFs, baskets, collateralized tokens, derivatives).
4. **Every observation retains source provenance and UTC timestamps** (`observed_at` and `received_at`) in an append-only ledger.
5. **Issuer claims, on-chain evidence, and independent verification remain distinguishable.**
6. **Stale, historical, or test-fixture data is explicitly labeled**, never presented as live market data.
7. **Observed facts, estimates, hypotheses, and analytical conclusions are explicitly separated.**
8. **Correlation is never assumed to be causation** when linking global events to financial entities.
9. **Read-only intelligence first:** no trading, wallet signing, or transaction execution is implemented.

For deeper design rationale and how Phases 2–7 build on this foundation, see [`docs/architecture.md`](docs/architecture.md).

## Repository structure

```text
.
├── alembic.ini                       # Alembic migration config
├── alembic/
│   ├── env.py                        # Loads Outrun metadata & OUTRUN_DATABASE_URL
│   └── versions/
│       └── 0001_initial_core_registry.py
├── docs/
│   └── architecture.md               # Architecture & Phase 2-7 integration notes
├── src/outrun/
│   ├── domain.py                     # Canonical domain primitives & vocabularies
│   ├── config.py                     # Pydantic-settings environment configuration
│   ├── logging.py                    # Structured JSON/text logging + request IDs
│   ├── errors.py                     # Application error hierarchy
│   ├── db/                           # SQLAlchemy 2.0 base types, ORM models, sessions
│   ├── schemas/                      # Pydantic v2 request/response schemas
│   ├── services/                     # RegistryService, IntelligenceService, mappers
│   ├── api/                          # Dependencies, middleware/errors, FastAPI routers
│   ├── main.py                       # FastAPI app factory & uvicorn CLI entrypoint
│   └── demo.py                       # End-to-end Phase 1 test-fixture demonstration
├── tests/                            # Domain, API, provenance, migration, and E2E tests
├── .env.example                      # Example environment configuration (no real secrets)
├── Dockerfile
├── docker-compose.yml                # PostgreSQL 16 + Outrun API development stack
└── pyproject.toml
```

## Quick start (local development)

Requires Python 3.11+ and PostgreSQL 16 (or Docker).

### 1. Create a virtual environment and install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

### 2. Configure environment variables

Copy the example environment file and set your own locally generated `POSTGRES_PASSWORD` in `.env` (which is ignored by Git):

```bash
cp .env.example .env
# Generate a local password and add it to POSTGRES_PASSWORD in .env:
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

Docker Compose, Alembic, and the local API all read credentials from `.env` (or your shell environment) and refuse to start without a configured database password. You may alternatively set `OUTRUN_DATABASE_URL` directly when connecting to an external or managed PostgreSQL instance.

### 3. Start PostgreSQL

Using Docker Compose (requires `POSTGRES_PASSWORD` in `.env` or the environment):

```bash
docker compose up -d postgres
```

Or run the full stack (PostgreSQL + automatic migrations + FastAPI server):

```bash
docker compose up --build
```

### 4. Run database migrations

```bash
alembic upgrade head
```

To verify clean rollback and re-application:

```bash
alembic downgrade base
alembic upgrade head
```

### 5. Start the API server

```bash
uvicorn outrun.main:get_asgi_app --factory --reload --host 0.0.0.0 --port 8000
```

Or via the installed console script:

```bash
outrun-api
```

Once running:
- **Health check:** `GET http://localhost:8000/health` and `GET http://localhost:8000/api/v1/health`
- **Interactive Swagger UI:** `http://localhost:8000/docs`
- **ReDoc specification:** `http://localhost:8000/redoc`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`

## End-to-end demonstration (test fixtures)

Run against a running local server (persisting records in PostgreSQL):

```bash
python -m outrun.demo --base-url http://localhost:8000
```

Or run standalone in-process against a temporary in-memory database:

```bash
python -m outrun.demo
```

This demonstration uses **clearly labeled test fixtures** (`is_test_fixture=true`, `source:fixture-*`)—not live market data—to:
1. Register NVIDIA Corporation as an issuer and NVIDIA as a canonical asset (`asset:nvidia`).
2. Register NVIDIA's NASDAQ equity instrument (`instrument:nvda:nasdaq:equity`).
3. Explicitly associate the instrument with the underlying NVIDIA asset.
4. Register NASDAQ as a venue (`venue:nasdaq`, MIC `XNAS`).
5. Associate the instrument and venue into a market (`market:nvda:nasdaq`).
6. Register test-fixture data sources.
7. Record a sourced `reference_price` observation with UTC timestamps and provenance metadata.
8. Record a sourced macroeconomic policy event with an explicit non-causal `hypothesis` link.
9. Retrieve the complete connected relationship graph and observations via `/api/v1/markets/market:nvda:nasdaq/context` and `/api/v1/assets/asset:nvidia/intelligence`.

## Running tests & linting

Fast test suite (SQLite in-memory + Alembic migration round-trip):

```bash
pytest -v
ruff check src tests alembic
```

Run the full test suite against a local PostgreSQL instance using the `POSTGRES_PASSWORD` configured in your `.env`:

```bash
set -a && source .env && set +a
OUTRUN_TEST_DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@localhost:5432/${POSTGRES_DB}" pytest -v
```

## Core API endpoints (`/api/v1`)

| Domain | Endpoints |
| --- | --- |
| **Health** | `GET /health`, `GET /api/v1/health` |
| **Data Sources** | `POST /sources`, `GET /sources`, `GET /sources/{id}`, `PATCH /sources/{id}` |
| **Issuers & Custodians** | `POST /issuers`, `GET /issuers`, `GET /issuers/{id}`, `PATCH /issuers/{id}` |
| **Assets** | `POST /assets`, `GET /assets`, `GET /assets/{id}`, `PATCH /assets/{id}`, `GET /assets/{id}/intelligence` |
| **Instruments & Links** | `POST /instruments`, `GET /instruments`, `GET /instruments/{id}`, `PATCH /instruments/{id}`, `POST /instruments/{id}/assets`, `GET /instruments/{id}/assets`, `DELETE /instruments/{id}/assets/{asset_id}` |
| **Venues** | `POST /venues`, `GET /venues`, `GET /venues/{id}`, `PATCH /venues/{id}` |
| **Markets** | `POST /markets`, `GET /markets`, `GET /markets/{id}`, `PATCH /markets/{id}`, `GET /markets/{id}/context` |
| **Observations (Append-Only)** | `POST /observations`, `GET /observations` (`as_of_received_at`, `latest_only`, `evidence_status`, `include_test_fixtures`), `GET /observations/{id}` |
| **Global Events** | `POST /events`, `GET /events`, `GET /events/{id}`, `POST /events/{id}/entities` |
| **Cross-Registry Search** | `GET /search?q=...&entity_types=...` |
| **Autonomous Runtime & Discovery** | `GET /runtime/status`, `POST /runtime/seed-reference`, `GET /runtime/jobs`, `POST /runtime/jobs/{id}/run`, `POST /runtime/run-cycle`, `GET /runtime/runs`, `GET /discovery/candidates`, `POST /discovery/candidates/{id}/review` |
| **Intelligence Query & Analytics** | `POST /intelligence/query`, `GET /intelligence/anomalies`, `POST /intelligence/events/{id}/analyze`, `GET /intelligence/analyses`, `GET /intelligence/analyses/{id}` |
| **Interactive Console UI** | `GET /` (read-only live console for NL queries, source health, market spreads, events, and discovery logs) |

## Autonomous intelligence sources (Phase 2)

With `OUTRUN_AUTO_SEED_REFERENCE=true` and `OUTRUN_WORKER_ENABLED=true`, Outrun automatically seeds its canonical reference catalog and polls legitimate, authoritative sources on schedule:

- **Active out of the box (no credentials required):**
  - **Kraken Public API** (`job:kraken-market-ticker`) — live spot prices, bid/ask, 24h open & volume for BTC, ETH, SOL, PAXG (tokenized gold), EUR/USD, plus automatic USD spot pair discovery.
  - **Coinbase Public Spot API** (`job:coinbase-spot`) — independent second venue for BTC/ETH/SOL enabling real cross-venue spread analysis.
  - **European Central Bank FX Reference XML** (`job:ecb-fx-reference`) — official daily Euro FX reference rates + automatic ISO-4217 currency discovery.
  - **U.S. Treasury Fiscal Data API** (`job:us-treasury-rates`) — official average interest rates on U.S. Treasury Bills, Notes, Bonds, and TIPS.
  - **Federal Reserve & ECB Press Releases RSS** (`job:fed-press-events`, `job:ecb-press-events`) — official central bank events automatically classified, linked via explicit transmission hypotheses, and analyzed.
  - **U.S. SEC EDGAR Company Registry** (`job:sec-edgar-discovery`) — official CIK reconciliation and automatic U.S. equity issuer/instrument discovery.
- **Optional credential-gated providers** (report `credentials_required` cleanly until keys are set in `.env`):
  - **FRED REST API** (`OUTRUN_FRED_API_KEY`) — DFF, DGS10, CPI, WTI, S&P 500, VIX.
  - **Finnhub Equities API** (`OUTRUN_FINNHUB_API_KEY`) — live U.S. equity quotes (NVDA, AAPL, MSFT, JPM, XOM).

## Performance & optional C++17 kernel

See [`docs/performance.md`](docs/performance.md) for benchmark results (`python benchmarks/bench_market_stats.py`) comparing pure Python vs the optional zero-dependency C++17 kernel (`src/outrun/native/market_stats.cpp`).

## Current scope & roadmap

- **Phase 1 (Implemented):** Canonical registry, PostgreSQL schema & Alembic migrations, append-only bi-temporal observations, sourced global events, FastAPI API, automated tests, and fixture demo.
- **Phase 2 (Implemented):** Reference universe population, autonomous background ingestion runtime, real authoritative adapters, automatic entity discovery & ambiguity queue, event-to-market analysis pipeline, natural-language intelligence query engine, C++17 numerical kernel & benchmarks, and interactive read-only console.
- **Phases 3–7 (Planned):** High-frequency order-book/derivative feeds, deeper historical econometric backtesting, pluggable LLM synthesis providers, public SDKs/MCP server, and cross-market scenario intelligence.
