"""Shared Pydantic v2 validation primitives, pagination envelopes, and error schemas."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

CANONICAL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._-]{0,127}$")


def validate_canonical_id(value: str) -> str:
    trimmed = value.strip()
    if not CANONICAL_ID_PATTERN.match(trimmed):
        raise ValueError(
            "canonical id must be 1-128 characters starting with an alphanumeric character "
            "and containing only letters, digits, ':', '.', '_', or '-'"
        )
    return trimmed


def validate_non_empty(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ValueError("value must be a non-empty string")
    return trimmed


def validate_optional_non_empty(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        raise ValueError("value must not be blank when provided")
    return trimmed


def validate_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware (e.g. include 'Z' or UTC offset)")
    return value.astimezone(timezone.utc)


def validate_finite_decimal(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("decimal value must be finite")
    return value


CanonicalId = Annotated[str, AfterValidator(validate_canonical_id)]
NonEmptyStr = Annotated[str, AfterValidator(validate_non_empty)]
OptionalNonEmptyStr = Annotated[str | None, AfterValidator(validate_optional_non_empty)]
UTCDateTime = Annotated[datetime, AfterValidator(validate_utc_datetime)]
FiniteDecimal = Annotated[Decimal, AfterValidator(validate_finite_decimal)]

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated list envelope."""

    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    has_more: bool


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    database: str
    database_error: str | None = None
    timestamp: datetime


class SearchHit(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    entity_type: str
    id: str
    name: str
    subtitle: str | None = None
    status: str | None = None
    updated_at: datetime | None = None
