"""Hard request-body limit enforced BEFORE the route runs (F6).

The import route previously declared `content: bytes`, so FastAPI buffered the
whole body before the parser's 1 MiB check could reject it. This middleware:

  * rejects an oversized Content-Length immediately;
  * otherwise reads at most max_bytes + 1 and rejects WITHOUT invoking the app,
    so no import job or partial data can be created;
  * replays the bounded body to the app, which covers chunked/streamed requests
    where Content-Length is absent or wrong;
  * applies to every HTTP method, including DELETE routes that parse a body.

Memory is bounded by the limit itself. This is defence in depth: a hard ingress
limit is still REQUIRED in production (deploy/Caddyfile.example).

Registered inside RequestContextMiddleware so a rejection carries the request
correlation id, X-Request-ID response header, and access log event.
"""

from __future__ import annotations

import json
from typing import Any

from pyrb.platform.errors import PROBLEM_CONTENT_TYPE, AppError, problem_document
from pyrb.platform.log import get_correlation_id


class RequestBodyTooLargeError(AppError):
    status_code = 413
    code = "platform.request_body_too_large"
    title = "Request Body Too Large"
    safe_detail = "The request body exceeds the maximum supported size."


def _content_length(scope: dict[str, Any]) -> int | None:
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
    return None


async def _reject(send: Any) -> None:
    payload = json.dumps(
        problem_document(
            status=RequestBodyTooLargeError.status_code,
            title=RequestBodyTooLargeError.title,
            detail=RequestBodyTooLargeError.safe_detail,
            code=RequestBodyTooLargeError.code,
            instance=get_correlation_id(),
        )
    ).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": RequestBodyTooLargeError.status_code,
            "headers": [
                (b"content-type", PROBLEM_CONTENT_TYPE.encode("ascii")),
                (b"content-length", str(len(payload)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": payload, "more_body": False})


class RequestBodyLimitMiddleware:
    def __init__(self, app: Any, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = _content_length(scope)
        if declared is not None and declared > self.max_bytes:
            await _reject(send)
            return
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                await _reject(send)
                return
            more = message.get("more_body", False)
        payload = bytes(body)
        delivered = False

        async def replay() -> dict[str, Any]:
            nonlocal delivered
            if delivered:
                return {"type": "http.disconnect"}
            delivered = True
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)
