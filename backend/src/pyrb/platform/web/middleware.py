"""Correlation-id and access-log middleware (P0.2 D10; ADR-016 Proposed).

Pure ASGI, no database work, so async is permitted here. P0.1 rule 25 restricts
DB-touching endpoints to sync def, which the health routes obey.
"""

from __future__ import annotations

import logging
import re
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pyrb.platform.log import reset_correlation_id, set_correlation_id

logger = logging.getLogger("pyrb.http")

REQUEST_ID_HEADER = "x-request-id"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware:
    """Assign or propagate a correlation id, echo it, and emit one access event.

    Query strings are deliberately never logged: they may carry sensitive values.
    An inbound request id is accepted only if it matches a strict charset and length,
    so a caller cannot inject control characters or oversized values into logs.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        correlation_id = supplied if _VALID_REQUEST_ID.match(supplied) else uuid4().hex
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = correlation_id
            await send(message)

        started = time.perf_counter()
        token = set_correlation_id(correlation_id)
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            try:
                logger.info(
                    "http.request",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],
                        "status_code": status_code,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    },
                )
            finally:
                reset_correlation_id(token)
