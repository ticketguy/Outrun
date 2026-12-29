"""Tests for environment-driven database credential resolution and secret hygiene."""

from __future__ import annotations

import secrets

import pytest
from sqlalchemy.engine import URL

from outrun.config import Settings


def test_settings_require_explicit_database_credentials(monkeypatch) -> None:
    for var in (
        "OUTRUN_DATABASE_URL",
        "OUTRUN_DB_PASSWORD",
        "POSTGRES_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)
    with pytest.raises(ValueError, match="Database credentials are not configured"):
        settings.resolve_database_url()


def test_settings_build_url_from_discrete_postgres_env_vars(monkeypatch) -> None:
    generated = f"p@ss/{secrets.token_urlsafe(12)}:test%1"
    monkeypatch.delenv("OUTRUN_DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_USER", "outrun_dev")
    monkeypatch.setenv("POSTGRES_DB", "outrun_db")
    monkeypatch.setenv("POSTGRES_PASSWORD", generated)
    monkeypatch.setenv("OUTRUN_DB_HOST", "postgres")
    monkeypatch.setenv("OUTRUN_DB_PORT", "5432")

    settings = Settings(_env_file=None)
    url = settings.resolve_database_url()
    assert isinstance(url, URL)
    assert url.drivername == "postgresql+psycopg"
    assert url.username == "outrun_dev"
    assert url.password == generated
    assert url.host == "postgres"
    assert url.port == 5432
    assert url.database == "outrun_db"
    # Secret values must not leak in repr(settings)
    assert generated not in repr(settings)


def test_settings_prefer_explicit_database_url_override(monkeypatch) -> None:
    monkeypatch.setenv("OUTRUN_DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.delenv("OUTRUN_DB_PASSWORD", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    settings = Settings(_env_file=None)
    assert settings.resolve_database_url() == "sqlite:///:memory:"
