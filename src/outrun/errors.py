"""Consistent application exception hierarchy."""

from __future__ import annotations

from typing import Any


class OutrunError(Exception):
    """Base error for predictable Outrun domain and service failures."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details


class ValidationError(OutrunError):
    status_code = 422
    code = "validation_error"


class NotFoundError(OutrunError):
    status_code = 404
    code = "not_found"


class ConflictError(OutrunError):
    status_code = 409
    code = "conflict"


class ReferenceNotFoundError(OutrunError):
    """Raised when a referenced canonical entity or source does not exist."""

    status_code = 422
    code = "reference_not_found"
