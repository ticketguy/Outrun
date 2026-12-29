"""Verify Alembic migrations upgrade and downgrade cleanly."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect

from alembic import command
from outrun.db import build_engine

EXPECTED_TABLES = {
    "assets",
    "data_sources",
    "discovery_candidates",
    "event_entities",
    "event_reactions",
    "event_sources",
    "events",
    "ingestion_jobs",
    "ingestion_runs",
    "instrument_assets",
    "instruments",
    "intelligence_analyses",
    "issuers",
    "markets",
    "observations",
    "venues",
}


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("OUTRUN_DATABASE_URL", db_url)

    # Clear cached settings so Alembic env.py sees the temporary URL.
    from outrun.config import get_settings

    get_settings.cache_clear()

    repo_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(repo_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(repo_root / "alembic"))

    try:
        command.upgrade(alembic_cfg, "head")
        engine = build_engine(db_url)
        try:
            tables = set(inspect(engine).get_table_names())
            assert EXPECTED_TABLES.issubset(tables)
        finally:
            engine.dispose()

        command.downgrade(alembic_cfg, "base")
        engine = build_engine(db_url)
        try:
            tables_after = set(inspect(engine).get_table_names())
            assert EXPECTED_TABLES.isdisjoint(tables_after)
        finally:
            engine.dispose()

        command.upgrade(alembic_cfg, "head")
    finally:
        get_settings.cache_clear()
