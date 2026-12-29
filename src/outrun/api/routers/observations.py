"""Append-only sourced observation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import (
    PaginationParams,
    get_intelligence_service,
    get_pagination,
)
from outrun.domain import SubjectType
from outrun.schemas import (
    ObservationCreate,
    ObservationResponse,
    PaginatedResponse,
    UTCDateTime,
)
from outrun.services import IntelligenceService

router = APIRouter(prefix="/observations", tags=["observations"])


@router.post(
    "",
    response_model=ObservationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a sourced observation (append-only)",
)
def record_observation(
    payload: ObservationCreate,
    staleness_seconds: int | None = Query(default=None, ge=1),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> ObservationResponse:
    return service.record_observation(payload, staleness_seconds=staleness_seconds)


@router.get(
    "",
    response_model=PaginatedResponse[ObservationResponse],
    summary="Query sourced observation history with bi-temporal as-of filtering",
)
def list_observations(
    subject_type: SubjectType | None = Query(default=None),
    subject_id: str | None = Query(default=None),
    metric: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    evidence_status: str | None = Query(default=None),
    information_kind: str | None = Query(default=None),
    observed_from: UTCDateTime | None = Query(default=None),
    observed_to: UTCDateTime | None = Query(default=None),
    as_of_received_at: UTCDateTime | None = Query(
        default=None,
        description=(
            "Restrict results to observations Outrun had received at or before this UTC time."
        ),
    ),
    include_test_fixtures: bool = Query(default=True),
    latest_only: bool = Query(
        default=False,
        description="When true, returns only the latest observation per (subject, metric, source).",
    ),
    staleness_seconds: int | None = Query(default=None, ge=1),
    pagination: PaginationParams = Depends(get_pagination),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> PaginatedResponse[ObservationResponse]:
    return service.list_observations(
        subject_type=subject_type,
        subject_id=subject_id,
        metric=metric,
        source_id=source_id,
        evidence_status=evidence_status,
        information_kind=information_kind,
        observed_from=observed_from,
        observed_to=observed_to,
        as_of_received_at=as_of_received_at,
        include_test_fixtures=include_test_fixtures,
        latest_only=latest_only,
        staleness_seconds=staleness_seconds,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{observation_id}",
    response_model=ObservationResponse,
    summary="Retrieve a single observation by canonical ID",
)
def get_observation(
    observation_id: str,
    staleness_seconds: int | None = Query(default=None, ge=1),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> ObservationResponse:
    return service.get_observation(observation_id, staleness_seconds=staleness_seconds)
