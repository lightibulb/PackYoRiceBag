# Integration test for login rate limiting wiring. No live PostgreSQL required:
# the limiter rejects the request before any database access.
from __future__ import annotations

from fastapi.testclient import TestClient

from pyrb.config import SecuritySettings, Settings
from pyrb.main import create_app


def _tight_rate_settings(base: Settings) -> Settings:
    tight = SecuritySettings(
        cookie_secure=False,
        login_rate_per_minute=1,
        login_rate_burst=1,
        lockout_max_failed_attempts=100,
        lockout_duration_minutes=1,
    )
    return Settings(
        _env_file=None,
        app=base.app,
        server=base.server,
        logging=base.logging,
        security=tight,
        database=base.database,
    )


def test_login_returns_429_when_rate_limit_exhausted(settings: Settings) -> None:
    app = create_app(_tight_rate_settings(settings))
    with TestClient(app) as client:
        # Exhaust the single allowed token out-of-band, then the HTTP call is limited.
        assert app.state.login_rate_limiter.consume("testclient") is True
        response = client.post(
            "/api/v1/auth/login",
            json={"login_identity": "nobody@example.com", "password": "x"},
        )
        assert response.status_code == 429
        assert response.json()["code"] == "iam.rate_limited"
