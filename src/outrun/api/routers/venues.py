"""Trading venue registration and retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import PaginationParams, get_pagination, get_registry_service
from outrun.schemas import PaginatedResponse, VenueCreate, VenueResponse, VenueUpdate
from outrun.services import RegistryService

router = APIRouter(prefix="/venues", tags=["venues"])


@router.post(
    "",
    response_model=VenueResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a trading venue",
)
def create_venue(
    payload: VenueCreate,
    service: RegistryService = Depends(get_registry_service),
) -> VenueResponse:
    return service.create_venue(payload)


@router.get(
    "",
    response_model=PaginatedResponse[VenueResponse],
    summary="List and filter trading venues",
)
def list_venues(
    q: str | None = Query(default=None, description="Search by venue id, name, or MIC."),
    venue_type: str | None = Query(default=None),
    jurisdiction: str | None = Query(default=None),
    mic: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[VenueResponse]:
    return service.list_venues(
        q=q,
        venue_type=venue_type,
        jurisdiction=jurisdiction,
        mic=mic,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{venue_id}",
    response_model=VenueResponse,
    summary="Retrieve a venue by canonical ID",
)
def get_venue(
    venue_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> VenueResponse:
    return service.get_venue(venue_id)


@router.patch(
    "/{venue_id}",
    response_model=VenueResponse,
    summary="Update a trading venue",
)
def update_venue(
    venue_id: str,
    payload: VenueUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> VenueResponse:
    return service.update_venue(venue_id, payload)
