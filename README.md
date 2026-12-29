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

## Current scope & roadmap

- **Phase 1 (Implemented):** Canonical registry, PostgreSQL schema & Alembic migrations, append-only bi-temporal observations, sourced global events, FastAPI API, automated tests, and fixture demo.
- **Phase 2 (Next):** Real external data ingestion adapters (market data feeds, economic calendars, central bank/macro series, and regulatory/event feeds) writing through Phase 1 provenance contracts.
- **Phases 3–7 (Planned):** Market microstructure analytics, event transmission analysis, specialist analytical workflows, frontend/SDK/MCP access layer, and cross-market scenario intelligence.
