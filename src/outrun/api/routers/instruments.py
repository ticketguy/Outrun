"""Instrument registration, retrieval, and underlying asset relationship endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status

from outrun.api.dependencies import PaginationParams, get_pagination, get_registry_service
from outrun.schemas import (
    InstrumentAssetLinkCreate,
    InstrumentAssetLinkResponse,
    InstrumentCreate,
    InstrumentResponse,
    InstrumentUpdate,
    PaginatedResponse,
)
from outrun.services import RegistryService

router = APIRouter(prefix="/instruments", tags=["instruments"])


@router.post(
    "",
    response_model=InstrumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a financial instrument",
)
def create_instrument(
    payload: InstrumentCreate,
    service: RegistryService = Depends(get_registry_service),
) -> InstrumentResponse:
    return service.create_instrument(payload)


@router.get(
    "",
    response_model=PaginatedResponse[InstrumentResponse],
    summary="List and filter instruments",
)
def list_instruments(
    q: str | None = Query(default=None, description="Search by id, name, or symbol."),
    kind: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
    asset_id: str | None = Query(default=None, description="Filter by linked underlying asset ID."),
    issuer_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[InstrumentResponse]:
    return service.list_instruments(
        q=q,
        kind=kind,
        symbol=symbol,
        asset_id=asset_id,
        issuer_id=issuer_id,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{instrument_id}",
    response_model=InstrumentResponse,
    summary="Retrieve an instrument with its underlying asset links",
)
def get_instrument(
    instrument_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> InstrumentResponse:
    return service.get_instrument(instrument_id)


@router.patch(
    "/{instrument_id}",
    response_model=InstrumentResponse,
    summary="Update an instrument",
)
def update_instrument(
    instrument_id: str,
    payload: InstrumentUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> InstrumentResponse:
    return service.update_instrument(instrument_id, payload)


@router.post(
    "/{instrument_id}/assets",
    response_model=InstrumentAssetLinkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Link an instrument to an underlying asset",
)
def link_instrument_asset(
    instrument_id: str,
    payload: InstrumentAssetLinkCreate,
    service: RegistryService = Depends(get_registry_service),
) -> InstrumentAssetLinkResponse:
    return service.link_instrument_asset(instrument_id, payload)


@router.get(
    "/{instrument_id}/assets",
    response_model=list[InstrumentAssetLinkResponse],
    summary="List underlying assets linked to an instrument",
)
def list_instrument_assets(
    instrument_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> list[InstrumentAssetLinkResponse]:
    return service.list_instrument_assets(instrument_id)


@router.delete(
    "/{instrument_id}/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an underlying asset link from an instrument",
)
def unlink_instrument_asset(
    instrument_id: str,
    asset_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> Response:
    service.unlink_instrument_asset(instrument_id, asset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
