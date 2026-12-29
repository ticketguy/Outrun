"""Database engine and session management."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def build_engine(
    database_url: str | URL,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL or SQLite."""

    url_str = (
        database_url.render_as_string(hide_password=True)
        if isinstance(database_url, URL)
        else database_url
    )
    is_sqlite = url_str.startswith("sqlite")

    kwargs: dict[str, Any] = {
        "echo": echo,
        "future": True,
        "pool_pre_ping": True,
    }

    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
        if url_str in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_size"] = pool_size
        kwargs["max_overflow"] = max_overflow

    engine = create_engine(database_url, **kwargs)

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy session factory bound to the given engine."""

    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def check_database_health(session: Session) -> tuple[bool, str | None]:
    """Verify database connectivity with a lightweight read-only query."""

    try:
        session.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # pragma: no cover - defensive health probe
        return False, str(exc)


def session_generator(
    session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Yield a scoped session and guarantee cleanup."""

    session = session_factory()
    try:
        yield session
    finally:
        session.close()
