"""Pytest fixtures supporting both fast SQLite tests and real PostgreSQL integration tests."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outrun.config import Settings
from outrun.db import Base, build_engine
from outrun.main import create_app


@pytest.fixture()
def db_engine() -> Iterator[Engine]:
    """Provide a clean database schema per test.

    Uses SQLite in-memory by default for fast local execution, or PostgreSQL when
    OUTRUN_TEST_DATABASE_URL is configured.
    """

    database_url = os.environ.get("OUTRUN_TEST_DATABASE_URL", "sqlite:///:memory:")
    engine = build_engine(database_url)
    is_in_memory_sqlite = database_url in ("sqlite://", "sqlite:///:memory:")
    if not is_in_memory_sqlite:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        if not is_in_memory_sqlite:
            Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(db_engine: Engine) -> Iterator[TestClient]:
    """FastAPI TestClient backed by a fresh database engine."""

    settings = Settings(
        _env_file=None,
        database_url=str(db_engine.url),
        environment="test",
        log_level="WARNING",
        log_format="json",
        default_staleness_seconds=300,
        worker_enabled=False,
        auto_seed_reference=False,
    )
    app = create_app(settings=settings, engine=db_engine)
    with TestClient(app) as test_client:
        yield test_client
