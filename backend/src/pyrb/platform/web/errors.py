"""Centralized exception handlers producing RFC 9457 problem documents (P0.2 D10).

Registered once at the composition root. No handler is duplicated in any route.
Stack traces, SQL, credentials and internal paths are never serialized to clients.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from pyrb.platform.errors import PROBLEM_CONTENT_TYPE, AppError, problem_document
from pyrb.platform.log import get_correlation_id

logger = logging.getLogger("pyrb.error")

_HTTP_CODES: dict[int, str] = {
    400: "platform.bad_request",
    401: "platform.unauthenticated",
    403: "platform.forbidden",
    404: "platform.not_found",
    405: "platform.method_not_allowed",
    409: "platform.conflict",
    422: "validation.invalid_field",
}


def _problem_response(
    *,
    status: int,
    title: str,
    detail: str,
    code: str,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    document = problem_document(
        status=status,
        title=title,
        detail=detail,
        code=code,
        instance=get_correlation_id(),
        errors=errors,
    )
    return JSONResponse(
        status_code=status,
        content=document,
        media_type=PROBLEM_CONTENT_TYPE,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Bind the platform error taxonomy to HTTP exactly once."""

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("app.error", exc_info=exc)
        else:
            logger.warning("app.rejected", extra={"operation": exc.code})
        return _problem_response(
            status=exc.status_code,
            title=exc.title,
            detail=exc.client_detail,
            code=exc.code,
            errors=exc.errors,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        field_errors: list[dict[str, Any]] = [
            {
                "loc": list(error.get("loc", ())),
                "msg": error.get("msg", ""),
                "type": error.get("type", ""),
            }
            for error in exc.errors()
        ]
        logger.info("request.validation_failed")
        return _problem_response(
            status=422,
            title="Request Validation Failed",
            detail="The request could not be validated.",
            code="validation.invalid_field",
            errors=field_errors,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        try:
            title = HTTPStatus(exc.status_code).phrase
        except ValueError:
            title = "HTTP Error"
        client_safe = isinstance(exc.detail, str) and exc.status_code < 500
        detail = exc.detail if client_safe else "Request failed."
        return _problem_response(
            status=exc.status_code,
            title=title,
            detail=detail,
            code=_HTTP_CODES.get(exc.status_code, "platform.http_error"),
        )

    @app.exception_handler(Exception)
    async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("app.unexpected_error")
        return _problem_response(
            status=500,
            title="Internal Server Error",
            detail="An internal error occurred.",
            code="platform.internal",
        )
