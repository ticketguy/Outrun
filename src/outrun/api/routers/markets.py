"""Market association endpoints and full market context view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import (
    PaginationParams,
    get_intelligence_service,
    get_pagination,
    get_registry_service,
)
from outrun.schemas import (
    MarketContextResponse,
    MarketCreate,
    MarketResponse,
    MarketUpdate,
    PaginatedResponse,
)
from outrun.services import IntelligenceService, RegistryService

router = APIRouter(prefix="/markets", tags=["markets"])


@router.post(
    "",
    response_model=MarketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Associate an instrument and venue into a canonical market",
)
def create_market(
    payload: MarketCreate,
    service: RegistryService = Depends(get_registry_service),
) -> MarketResponse:
    return service.create_market(payload)


@router.get(
    "",
    response_model=PaginatedResponse[MarketResponse],
    summary="List and filter markets",
)
def list_markets(
    q: str | None = Query(
        default=None, description="Search by id, venue symbol, or quote currency."
    ),
    instrument_id: str | None = Query(default=None),
    venue_id: str | None = Query(default=None),
    asset_id: str | None = Query(
        default=None, description="Filter markets exposing a given asset."
    ),
    quote_currency: str | None = Query(default=None),
    market_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[MarketResponse]:
    return service.list_markets(
        q=q,
        instrument_id=instrument_id,
        venue_id=venue_id,
        asset_id=asset_id,
        quote_currency=quote_currency,
        market_type=market_type,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{market_id}",
    response_model=MarketResponse,
    summary="Retrieve a market by canonical ID",
)
def get_market(
    market_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> MarketResponse:
    return service.get_market(market_id)


@router.patch(
    "/{market_id}",
    response_model=MarketResponse,
    summary="Update market metadata or status",
)
def update_market(
    market_id: str,
    payload: MarketUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> MarketResponse:
    return service.update_market(market_id, payload)


@router.get(
    "/{market_id}/context",
    response_model=MarketContextResponse,
    summary=(
        "Retrieve a market with its instrument, underlying assets, venue, observations, and events"
    ),
)
def get_market_context(
    market_id: str,
    staleness_seconds: int | None = Query(default=None, ge=1),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> MarketContextResponse:
    return service.get_market_context(market_id, staleness_seconds=staleness_seconds)
