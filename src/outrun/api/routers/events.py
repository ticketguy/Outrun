"""Global financial and economic event endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import (
    PaginationParams,
    get_intelligence_service,
    get_pagination,
)
from outrun.domain import SubjectType
from outrun.schemas import (
    EventCreate,
    EventEntityLinkCreate,
    EventEntityLinkResponse,
    EventResponse,
    PaginatedResponse,
    UTCDateTime,
)
from outrun.services import IntelligenceService

router = APIRouter(prefix="/events", tags=["events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a sourced global event",
)
def record_event(
    payload: EventCreate,
    service: IntelligenceService = Depends(get_intelligence_service),
) -> EventResponse:
    return service.record_event(payload)


@router.get(
    "",
    response_model=PaginatedResponse[EventResponse],
    summary="List and filter global events",
)
def list_events(
    q: str | None = Query(default=None, description="Search by id, title, or summary."),
    category: str | None = Query(default=None),
    region: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    entity_type: SubjectType | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    occurred_from: UTCDateTime | None = Query(default=None),
    occurred_to: UTCDateTime | None = Query(default=None),
    include_test_fixtures: bool = Query(default=True),
    pagination: PaginationParams = Depends(get_pagination),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> PaginatedResponse[EventResponse]:
    return service.list_events(
        q=q,
        category=category,
        region=region,
        severity=severity,
        source_id=source_id,
        entity_type=entity_type,
        entity_id=entity_id,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        include_test_fixtures=include_test_fixtures,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Retrieve a global event with its sources and entity links",
)
def get_event(
    event_id: str,
    service: IntelligenceService = Depends(get_intelligence_service),
) -> EventResponse:
    return service.get_event(event_id)


@router.post(
    "/{event_id}/entities",
    response_model=EventEntityLinkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Link a global event to a canonical registry entity with explicit epistemic status",
)
def link_event_entity(
    event_id: str,
    payload: EventEntityLinkCreate,
    service: IntelligenceService = Depends(get_intelligence_service),
) -> EventEntityLinkResponse:
    return service.link_event_entity(event_id, payload)
