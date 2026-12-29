"""Cross-registry search endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from outrun.api.dependencies import PaginationParams, get_pagination, get_registry_service
from outrun.schemas import PaginatedResponse, SearchHit
from outrun.services import RegistryService

router = APIRouter(prefix="/search", tags=["search"])


@router.get(
    "",
    response_model=PaginatedResponse[SearchHit],
    summary="Search across canonical registry entities and global events",
)
def search_registry(
    q: str = Query(..., min_length=1, description="Case-insensitive search term."),
    entity_types: list[str] | None = Query(
        default=None,
        description=(
            "Optional entity types to restrict search to "
            "(asset, instrument, issuer, venue, market, source, event)."
        ),
    ),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[SearchHit]:
    return service.search_registry(
        q=q,
        entity_types=entity_types,
        limit=pagination.limit,
        offset=pagination.offset,
    )
