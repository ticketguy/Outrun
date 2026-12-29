"""Issuer and custodian registration and retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from outrun.api.dependencies import PaginationParams, get_pagination, get_registry_service
from outrun.schemas import IssuerCreate, IssuerResponse, IssuerUpdate, PaginatedResponse
from outrun.services import RegistryService

router = APIRouter(prefix="/issuers", tags=["issuers"])


@router.post(
    "",
    response_model=IssuerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an issuer or custodian",
)
def create_issuer(
    payload: IssuerCreate,
    service: RegistryService = Depends(get_registry_service),
) -> IssuerResponse:
    return service.create_issuer(payload)


@router.get(
    "",
    response_model=PaginatedResponse[IssuerResponse],
    summary="List and filter issuers",
)
def list_issuers(
    q: str | None = Query(default=None, description="Search by id, name, or legal name."),
    issuer_type: str | None = Query(default=None),
    jurisdiction: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination),
    service: RegistryService = Depends(get_registry_service),
) -> PaginatedResponse[IssuerResponse]:
    return service.list_issuers(
        q=q,
        issuer_type=issuer_type,
        jurisdiction=jurisdiction,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{issuer_id}",
    response_model=IssuerResponse,
    summary="Retrieve an issuer by canonical ID",
)
def get_issuer(
    issuer_id: str,
    service: RegistryService = Depends(get_registry_service),
) -> IssuerResponse:
    return service.get_issuer(issuer_id)


@router.patch(
    "/{issuer_id}",
    response_model=IssuerResponse,
    summary="Update an issuer",
)
def update_issuer(
    issuer_id: str,
    payload: IssuerUpdate,
    service: RegistryService = Depends(get_registry_service),
) -> IssuerResponse:
    return service.update_issuer(issuer_id, payload)
