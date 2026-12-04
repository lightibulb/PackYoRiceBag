# Integration tests for application creation and liveness.
# No PostgreSQL required.
from __future__ import annotations

from fastapi.testclient import TestClient

from pyrb.config import AppSettings, SecuritySettings, Settings
from pyrb.main import create_app


def test_no_engine_before_startup(settings: Settings) -> None:
    app = create_app(settings)
    assert getattr(app.state, "db_engine", None) is None


def test_liveness_is_independent_of_database(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert "x-request-id" in response.headers


def test_openapi_available_in_development(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/openapi.json").status_code == 200


def test_docs_disabled_in_production(settings: Settings) -> None:
    # Production guards require a Secure cookie; the dev fixture defaults it to False.
    prod = Settings(
        _env_file=None,
        app=AppSettings(environment="production", debug=False, docs_enabled=False),
        server=settings.server,
        logging=settings.logging,
        security=SecuritySettings(cookie_secure=True),
        database=settings.database,
    )
    app = create_app(prod)
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 404
