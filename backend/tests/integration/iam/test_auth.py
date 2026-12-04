# Integration tests for IAM authentication.
# Requires real PostgreSQL. Marker: integration, db.
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session as SASession

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hasher
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.ids import uuid7

PASSWORD = "correct-password"


@pytest.fixture
def test_user(db_session: SASession) -> User:
    # Unique identity per test: uq_user_login_identity would reject a reused constant.
    user = User(
        id=uuid7(),
        login_identity=f"auth-{uuid7()}@example.com",
        password_hash=hasher.hash(PASSWORD),
        display_name="Test User",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    return user


@pytest.mark.db
def test_login_success(db_settings: Settings, test_user: User) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"login_identity": test_user.login_identity, "password": PASSWORD},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["user_id"] == str(test_user.id)
        assert "csrf_token" in body
        assert "pyrb_session" in response.cookies


@pytest.mark.db
def test_login_invalid_password(db_settings: Settings, test_user: User) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"login_identity": test_user.login_identity, "password": "wrong-password"},
        )
        assert response.status_code == 401
        assert response.json()["code"] == "iam.authentication_failed"


@pytest.mark.db
def test_session_endpoint_requires_auth(db_settings: Settings) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/session")
        assert response.status_code == 401
