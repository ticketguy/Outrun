"""FastAPI application factory, autonomous worker lifecycle, and uvicorn entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import APIRouter, FastAPI
from sqlalchemy import Engine

from outrun import __version__
from outrun.api.error_handlers import register_middleware_and_error_handlers
from outrun.api.routers import (
    assets_router,
    events_router,
    health_router,
    instruments_router,
    intelligence_query_router,
    issuers_router,
    markets_router,
    observations_router,
    runtime_router,
    search_router,
    sources_router,
    ui_router,
    venues_router,
)
from outrun.config import Settings, get_settings
from outrun.db.session import build_engine, build_session_factory
from outrun.logging import configure_logging
from outrun.runtime import AutonomousRuntime


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
) -> FastAPI:
    """Build and configure the Outrun FastAPI application and optional autonomous runtime."""

    resolved_settings = settings or get_settings()
    configure_logging(level=resolved_settings.log_level, log_format=resolved_settings.log_format)

    db_engine = engine or build_engine(
        resolved_settings.resolve_database_url(),
        echo=resolved_settings.database_echo,
        pool_size=resolved_settings.database_pool_size,
        max_overflow=resolved_settings.database_max_overflow,
    )
    owns_engine = engine is None
    session_factory = build_session_factory(db_engine)
    runtime = AutonomousRuntime(session_factory, resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if resolved_settings.worker_enabled:
            await runtime.start()
        elif resolved_settings.auto_seed_reference:
            runtime.bootstrap_sync()
        try:
            yield
        finally:
            await runtime.stop()
            if owns_engine:
                db_engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        description=(
            "Read-only autonomous financial and global event intelligence platform. "
            "Combines the Universal Market Intelligence Network (UMIN) canonical registry, "
            "autonomous data ingestion, entity discovery, event-to-market analysis, and "
            "evidence-grounded natural-language querying."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.engine = db_engine
    app.state.session_factory = session_factory
    app.state.runtime = runtime

    register_middleware_and_error_handlers(app)

    # Read-only interactive intelligence console and top-level health probe.
    app.include_router(ui_router)
    app.include_router(health_router)

    api_v1 = APIRouter(prefix=resolved_settings.api_prefix)
    api_v1.include_router(health_router)
    api_v1.include_router(sources_router)
    api_v1.include_router(issuers_router)
    api_v1.include_router(assets_router)
    api_v1.include_router(instruments_router)
    api_v1.include_router(venues_router)
    api_v1.include_router(markets_router)
    api_v1.include_router(observations_router)
    api_v1.include_router(events_router)
    api_v1.include_router(search_router)
    api_v1.include_router(runtime_router)
    api_v1.include_router(intelligence_query_router)
    app.include_router(api_v1)

    return app


def get_asgi_app() -> FastAPI:
    """ASGI factory entrypoint for uvicorn --factory outrun.main:get_asgi_app."""

    return create_app()


def run() -> None:
    """Start the API server via CLI entrypoint."""

    settings = get_settings()
    uvicorn.run(
        "outrun.main:get_asgi_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_config=None,
    )


if __name__ == "__main__":
    run()
