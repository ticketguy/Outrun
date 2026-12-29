"""FastAPI dependency providers for DB sessions, services, and pagination."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from outrun.config import Settings
from outrun.services import IntelligenceService, RegistryService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Generator[Session, None, None]:
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_registry_service(session: Session = Depends(get_db)) -> RegistryService:
    return RegistryService(session)


def get_intelligence_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> IntelligenceService:
    return IntelligenceService(
        session,
        default_staleness_seconds=settings.default_staleness_seconds,
    )


@dataclass(frozen=True, slots=True)
class PaginationParams:
    limit: int
    offset: int


def get_pagination(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200, description="Maximum items to return."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip."),
) -> PaginationParams:
    settings: Settings = request.app.state.settings
    effective_limit = limit if limit is not None else settings.default_page_limit
    effective_limit = min(effective_limit, settings.max_page_limit)
    return PaginationParams(limit=effective_limit, offset=offset)
