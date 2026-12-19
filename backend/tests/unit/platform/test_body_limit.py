"""Request-body limit middleware: bounded buffering, all methods, correlation."""

from __future__ import annotations

import logging

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from pyrb.platform.log import get_correlation_id
from pyrb.platform.web.body_limit import RequestBodyLimitMiddleware
from pyrb.platform.web.middleware import RequestContextMiddleware

MAX_BYTES = 16


class _ContextCapture(logging.Handler):
    """Capture the correlation context active at emit time, not later."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[tuple[logging.LogRecord, str | None]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append((record, get_correlation_id()))


def _build_app() -> tuple[Starlette, list[int]]:
    called: list[int] = []

    async def endpoint(request: Request) -> JSONResponse:
        called.append(1)
        body = await request.body()
        return JSONResponse({"length": len(body), "method": request.method})

    app = Starlette(
        routes=[Route("/echo", endpoint, methods=["GET", "POST", "PUT", "PATCH", "DELETE"])]
    )
    app.add_middleware(RequestBodyLimitMiddleware, max_bytes=MAX_BYTES)
    app.add_middleware(RequestContextMiddleware)
    return app, called


def _client(app: Starlette) -> TestClient:
    return TestClient(app)


def test_oversized_delete_rejected_with_correlation_and_access_log() -> None:
    app, called = _build_app()
    capture = _ContextCapture()
    http_logger = logging.getLogger("pyrb.http")
    old_level = http_logger.level
    http_logger.setLevel(logging.INFO)
    http_logger.addHandler(capture)
    try:
        with _client(app) as client:
            response = client.request(
                "DELETE",
                "/echo",
                content=b"x" * (MAX_BYTES + 1),
                headers={"content-type": "application/json", "x-request-id": "trace-123_abc"},
            )
    finally:
        http_logger.removeHandler(capture)
        http_logger.setLevel(old_level)

    assert not called
    assert response.status_code == 413
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["x-request-id"] == "trace-123_abc"
    body = response.json()
    assert body["status"] == 413
    assert body["code"] == "platform.request_body_too_large"
    assert body["instance"] == "trace-123_abc"
    assert len(capture.records) == 1
    record, active_correlation = capture.records[0]
    assert active_correlation == "trace-123_abc"
    assert record.method == "DELETE"
    assert record.path == "/echo"
    assert record.status_code == 413


def test_chunked_oversized_delete_rejected() -> None:
    app, called = _build_app()

    def chunks():
        yield b"a" * 10
        yield b"b" * 10

    with _client(app) as client:
        response = client.request(
            "DELETE",
            "/echo",
            content=chunks(),
            headers={"content-type": "application/json"},
        )

    assert not called
    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "platform.request_body_too_large"
    assert body["instance"] == response.headers["x-request-id"]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "GET"])
def test_oversized_body_rejected_for_every_http_method(method: str) -> None:
    app, called = _build_app()
    with _client(app) as client:
        response = client.request(
            method,
            "/echo",
            content=b"z" * (MAX_BYTES + 1),
            headers={"content-type": "application/json"},
        )
    assert not called
    assert response.status_code == 413
    assert response.json()["code"] == "platform.request_body_too_large"


def test_delete_body_at_limit_reaches_route_unchanged() -> None:
    app, called = _build_app()
    with _client(app) as client:
        response = client.request(
            "DELETE",
            "/echo",
            content=b"z" * MAX_BYTES,
            headers={"content-type": "application/json"},
        )
    assert called == [1]
    assert response.status_code == 200
    assert response.json() == {"length": MAX_BYTES, "method": "DELETE"}
