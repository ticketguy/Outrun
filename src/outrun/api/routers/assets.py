"""Canonical asset endpoints and unified asset intelligence view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import (
    PaginationParams,
    get_intelligence_service,
    get_pagination,
    get_registry_service,
)
from outrun.schemas import (
    AssetCreate,
    AssetIntelligenceResponse,
    AssetResponse,
    AssetUpdate,
    PaginatedResponse,
)
from outrun.services import IntelligenceService, RegistryService

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post(
    "",
    response_model=AssetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a canonical asset",
)
def create_asset(
    payload: AssetCreate,
    service: RegistryService = Depends(get_registry_service),
) -> AssetResponse:
    return service.create_asset(payload)


@router.get(
    "",
    response_model=PaginatedResponse[AssetResponse],
    summary="List and filter canonical assets",
)
def list_assets(
    q: str | None = Query(default=None, description="Search by asset id, name, or description."),
    asset_class: str | None = Query(default=None),
    issuer_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[AssetResponse]:
    return service.list_assets(
        q=q,
        asset_class=asset_class,
        issuer_id=issuer_id,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{asset_id}",
    response_model=AssetResponse,
    summary="Retrieve an asset by canonical ID",
)
def get_asset(
    asset_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> AssetResponse:
    return service.get_asset(asset_id)


@router.patch(
    "/{asset_id}",
    response_model=AssetResponse,
    summary="Update a canonical asset",
)
def update_asset(
    asset_id: str,
    payload: AssetUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> AssetResponse:
    return service.update_asset(asset_id, payload)


@router.get(
    "/{asset_id}/intelligence",
    response_model=AssetIntelligenceResponse,
    summary="Retrieve complete canonical relationships, observations, and events for an asset",
)
def get_asset_intelligence(
    asset_id: str,
    staleness_seconds: int | None = Query(default=None, ge=1),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> AssetIntelligenceResponse:
    return service.get_asset_intelligence(asset_id, staleness_seconds=staleness_seconds)
