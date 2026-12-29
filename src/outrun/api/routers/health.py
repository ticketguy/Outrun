"""Health check endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from outrun import __version__
from outrun.api.dependencies import get_app_settings, get_db
from outrun.config import Settings
from outrun.db.session import check_database_health
from outrun.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service and database health check")
def health_check(
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    db_ok, db_error = check_database_health(session)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
        database="ok" if db_ok else "unavailable",
        database_error=db_error,
        timestamp=datetime.now(timezone.utc),
    )
