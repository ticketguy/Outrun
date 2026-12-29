"""Application configuration and environment management."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env files.

    Database credentials are never hardcoded. Configure either:
    - ``OUTRUN_DATABASE_URL`` directly, or
    - Discrete PostgreSQL settings (``OUTRUN_DB_PASSWORD`` or ``POSTGRES_PASSWORD``,
      alongside host, port, database name, and username).
    """

    model_config = SettingsConfigDict(
        env_prefix="OUTRUN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Outrun Core Intelligence Platform"
    environment: Literal["development", "test", "staging", "production"] = "development"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: SecretStr | None = Field(
        default=None,
        description="Optional full SQLAlchemy database URL override (e.g. for cloud DBs or tests).",
    )
    db_host: str = Field(
        default="localhost",
        validation_alias=AliasChoices("OUTRUN_DB_HOST", "POSTGRES_HOST"),
    )
    db_port: int = Field(
        default=5432,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("OUTRUN_DB_PORT", "POSTGRES_PORT"),
    )
    db_name: str = Field(
        default="outrun",
        validation_alias=AliasChoices("OUTRUN_DB_NAME", "POSTGRES_DB"),
    )
    db_user: str = Field(
        default="outrun",
        validation_alias=AliasChoices("OUTRUN_DB_USER", "POSTGRES_USER"),
    )
    db_password: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("OUTRUN_DB_PASSWORD", "POSTGRES_PASSWORD"),
    )

    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    default_page_limit: int = Field(default=50, ge=1, le=200)
    max_page_limit: int = Field(default=200, ge=1, le=1000)

    # Freshness threshold in seconds used to flag potentially stale observations explicitly.
    default_staleness_seconds: int = Field(default=300, ge=1)

    # Phase 2 autonomous runtime settings
    worker_enabled: bool = False
    auto_seed_reference: bool = False
    worker_tick_seconds: float = Field(default=5.0, ge=0.5, le=300.0)
    http_user_agent: str = "OutrunIntelligence/0.2 (research@outrun.local)"
    http_timeout_seconds: float = Field(default=12.0, ge=1.0, le=60.0)

    # Optional external provider credentials (never hardcoded; leave unset if unused)
    fred_api_key: SecretStr | None = Field(default=None)
    finnhub_api_key: SecretStr | None = Field(default=None)

    def resolve_database_url(self) -> str | URL:
        """Resolve a SQLAlchemy connection target from configured environment variables.

        Raises ValueError if neither ``OUTRUN_DATABASE_URL`` nor a non-empty database
        password (``OUTRUN_DB_PASSWORD`` / ``POSTGRES_PASSWORD``) is provided.
        """

        if self.database_url is not None:
            raw_url = self.database_url.get_secret_value().strip()
            if raw_url:
                return raw_url

        password = self.db_password.get_secret_value() if self.db_password is not None else ""
        if not password.strip():
            raise ValueError(
                "Database credentials are not configured. Set OUTRUN_DATABASE_URL or "
                "provide POSTGRES_PASSWORD / OUTRUN_DB_PASSWORD in your environment or .env file."
            )

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.db_user,
            password=password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""

    return Settings()
