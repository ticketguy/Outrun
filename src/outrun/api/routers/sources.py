"""Data source registration and retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import PaginationParams, get_pagination, get_registry_service
from outrun.schemas import (
    DataSourceCreate,
    DataSourceResponse,
    DataSourceUpdate,
    PaginatedResponse,
)
from outrun.services import RegistryService

router = APIRouter(prefix="/sources", tags=["sources"])


@router.post(
    "",
    response_model=DataSourceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a data source",
)
def create_source(
    payload: DataSourceCreate,
    service: RegistryService = Depends(get_registry_service),
) -> DataSourceResponse:
    return service.create_source(payload)


@router.get(
    "",
    response_model=PaginatedResponse[DataSourceResponse],
    summary="List and filter registered data sources",
)
def list_sources(
    q: str | None = Query(default=None, description="Search by source id, name, or publisher."),
    source_type: str | None = Query(default=None),
    reliability_tier: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[DataSourceResponse]:
    return service.list_sources(
        q=q,
        source_type=source_type,
        reliability_tier=reliability_tier,
        is_active=is_active,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{source_id}",
    response_model=DataSourceResponse,
    summary="Retrieve a data source by canonical ID",
)
def get_source(
    source_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> DataSourceResponse:
    return service.get_source(source_id)


@router.patch(
    "/{source_id}",
    response_model=DataSourceResponse,
    summary="Update a registered data source",
)
def update_source(
    source_id: str,
    payload: DataSourceUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> DataSourceResponse:
    return service.update_source(source_id, payload)
