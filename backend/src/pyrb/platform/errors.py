"""Platform error taxonomy and RFC 9457 problem documents (P0.2 D10).

Module-specific business error codes are deliberately NOT defined here.
"""

from __future__ import annotations

from typing import Any, Final

PROBLEM_CONTENT_TYPE: Final[str] = "application/problem+json"


class AppError(Exception):
    """Base class for all expected application errors."""

    status_code: int = 500
    code: str = "platform.internal"
    title: str = "Internal Server Error"
    safe_detail: str = "An internal error occurred."

    def __init__(
        self,
        detail: str | None = None,
        *,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.detail = detail or self.safe_detail
        self.errors: list[dict[str, Any]] = errors or []
        super().__init__(self.detail)

    @property
    def client_detail(self) -> str:
        if self.status_code >= 500:
            return self.safe_detail
        return self.detail


class ValidationFailure(AppError):
    status_code = 422
    code = "validation.invalid_field"
    title = "Request Validation Failed"
    safe_detail = "The request could not be validated."


class NotFoundError(AppError):
    status_code = 404
    code = "platform.not_found"
    title = "Resource Not Found"
    safe_detail = "The requested resource was not found."


class PermissionDeniedError(AppError):
    status_code = 403
    code = "platform.forbidden"
    title = "Forbidden"
    safe_detail = "The request is not permitted."


class ConflictError(AppError):
    status_code = 409
    code = "platform.conflict"
    title = "Conflict"
    safe_detail = "The request conflicts with current state."


class InfrastructureError(AppError):
    status_code = 503
    code = "platform.database_unavailable"
    title = "Service Unavailable"
    safe_detail = "A required dependency is temporarily unavailable."


class UnexpectedError(AppError):
    status_code = 500
    code = "platform.internal"
    title = "Internal Server Error"
    safe_detail = "An internal error occurred."


def problem_document(
    *,
    status: int,
    title: str,
    detail: str,
    code: str,
    instance: str | None = None,
    errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build an RFC 9457 problem document. Never includes stack traces or internals."""
    document: dict[str, Any] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "instance": instance or "",
    }
    if errors:
        document["errors"] = errors
    return document


def integrity_constraint_name(exc: Exception) -> str:
    """Best-effort violated-constraint name from a driver integrity error.

    Pure duck-typing: this module must not import SQLAlchemy. Returns an empty
    string when the driver exposes no constraint name, so callers can re-raise
    rather than disguise an unknown failure as a domain conflict (finding G4).
    """
    diag = getattr(getattr(exc, "orig", None), "diag", None)
    return getattr(diag, "constraint_name", "") or ""
