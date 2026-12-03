# Integration tests for centralized RFC 9457 error handling.

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.platform.errors import NotFoundError, ValidationFailure


class _Body(BaseModel):
    n: int


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)

    @app.get("/boom/not-found")
    def _not_found() -> None:
        raise NotFoundError("widget missing")

    @app.get("/boom/validation")
    def _validation() -> None:
        raise ValidationFailure(errors=[{"loc": ["x"], "msg": "bad", "type": "t"}])

    @app.get("/boom/unexpected")
    def _unexpected() -> None:
        raise RuntimeError("kaboom")

    @app.post("/boom/request-validation")
    def _request_validation(body: _Body) -> None:
        return None

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_app_error_is_problem_json(client: TestClient) -> None:
    response = client.get("/boom/not-found")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "platform.not_found"
    assert body["status"] == 404
    assert "Traceback" not in response.text


def test_validation_failure_carries_field_errors(client: TestClient) -> None:
    response = client.get("/boom/validation")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation.invalid_field"
    assert body["errors"] == [{"loc": ["x"], "msg": "bad", "type": "t"}]


def test_unexpected_error_is_generic_and_not_leaked(client: TestClient) -> None:
    response = client.get("/boom/unexpected")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "platform.internal"
    assert body["detail"] == "An internal error occurred."
    assert "kaboom" not in response.text
    assert "Traceback" not in response.text


def test_fastapi_request_validation_is_problem_json(client: TestClient) -> None:
    response = client.post("/boom/request-validation", json={"n": "not-an-int"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation.invalid_field"
    assert isinstance(body["errors"], list)
    assert "input" not in response.text


def test_unknown_path_is_problem_json(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
