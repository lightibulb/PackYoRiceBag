# F6 regression: oversized bodies rejected BEFORE the route creates anything.
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.mdm.application.import_rules import MAX_FILE_BYTES
from pyrb.modules.mdm.infrastructure.import_models import ImportJob
from pyrb.platform.db import create_session_factory

pytestmark = [pytest.mark.db, pytest.mark.security]


def _client(db_settings: Settings) -> TestClient:
    client = TestClient(create_app(db_settings))
    client.__enter__()
    return client


def test_oversized_body_rejected_and_no_job_created(db_settings, db_engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    before = session.execute(select(func.count()).select_from(ImportJob)).scalar_one()
    session.close()
    client = _client(db_settings)
    try:
        response = client.post(
            "/api/v1/mdm/imports",
            params={"org_id": "00000000-0000-7000-8000-000000000000", "entity_type": "unit"},
            content=b"x" * (MAX_FILE_BYTES + 1),
            headers={"Content-Type": "text/csv"},
        )
        assert response.status_code == 413, response.status_code
        assert response.json()["code"] == "platform.request_body_too_large"
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.headers["x-request-id"]
        assert response.json()["instance"] == response.headers["x-request-id"]
    finally:
        client.__exit__(None, None, None)
    session = factory()
    try:
        after = session.execute(select(func.count()).select_from(ImportJob)).scalar_one()
        assert after == before
    finally:
        session.close()


def test_chunked_oversized_body_rejected(db_settings) -> None:
    """No usable Content-Length: the middleware must still bound the body."""
    client = _client(db_settings)
    try:

        def chunks():
            for _ in range(3):
                yield b"y" * (MAX_FILE_BYTES // 2)

        response = client.post(
            "/api/v1/mdm/imports",
            params={"org_id": "00000000-0000-7000-8000-000000000000", "entity_type": "unit"},
            content=chunks(),
            headers={"Content-Type": "text/csv"},
        )
        assert response.status_code == 413
        assert response.json()["code"] == "platform.request_body_too_large"
        assert response.json()["instance"] == response.headers["x-request-id"]
    finally:
        client.__exit__(None, None, None)


def test_body_at_limit_is_not_rejected_by_the_middleware(db_settings) -> None:
    """Exactly at the limit must reach the route (auth fails first, not size)."""
    client = _client(db_settings)
    try:
        response = client.post(
            "/api/v1/mdm/imports",
            params={"org_id": "00000000-0000-7000-8000-000000000000", "entity_type": "unit"},
            content=b"z" * MAX_FILE_BYTES,
            headers={"Content-Type": "text/csv"},
        )
        assert response.status_code != 413 or (
            response.json().get("code") != "platform.request_body_too_large"
        )
    finally:
        client.__exit__(None, None, None)


def test_oversized_delete_body_is_bounded_and_correlated(db_settings) -> None:
    """DELETE routes with parsed bodies are bounded by the same middleware."""
    client = _client(db_settings)
    try:
        response = client.request(
            "DELETE",
            "/api/v1/config/values",
            json={"key": "x" * (MAX_FILE_BYTES + 1)},
        )
        assert response.status_code == 413, response.status_code
        body = response.json()
        assert body["code"] == "platform.request_body_too_large"
        assert response.headers["x-request-id"]
        assert body["instance"] == response.headers["x-request-id"]
    finally:
        client.__exit__(None, None, None)
