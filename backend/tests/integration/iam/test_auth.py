# Integration tests for IAM authentication.
# Requires real PostgreSQL. Marker: integration, db.
from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hasher
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.audit.catalogue import AUTH_LOGIN_SUCCEEDED, AUTH_LOGOUT
from pyrb.platform.audit.models import AuditEvent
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
        assert "session_id" not in body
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


@pytest.mark.db
def test_auth_responses_disable_caching(db_settings: Settings, test_user: User) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"login_identity": test_user.login_identity, "password": PASSWORD},
        )
        assert login.status_code == 200
        assert login.headers["cache-control"] == "no-store"
        assert login.headers["pragma"] == "no-cache"

        session = client.get("/api/v1/auth/session")
        assert session.status_code == 200
        assert session.headers["cache-control"] == "no-store"
        assert session.headers["pragma"] == "no-cache"

        logout = client.post(
            "/api/v1/auth/logout",
            headers={"x-csrf-token": login.json()["csrf_token"]},
        )
        assert logout.status_code == 204
        assert logout.headers["cache-control"] == "no-store"
        assert logout.headers["pragma"] == "no-cache"


def _login(client: TestClient, user: User) -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={"login_identity": user.login_identity, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _only_session(db_session: SASession, user: User) -> SessionModel:
    db_session.expire_all()
    rows = db_session.scalars(select(SessionModel).where(SessionModel.user_id == user.id)).all()
    assert len(rows) == 1
    return rows[0]


@pytest.mark.db
def test_login_token_is_hashed_and_audit_uses_internal_id(
    db_settings: Settings, db_session: SASession, test_user: User
) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        body = _login(client, test_user)
        token = client.cookies.get("pyrb_session")
        assert token
        assert "session_id" not in body
        assert client.get("/api/v1/auth/session").status_code == 200

        row = _only_session(db_session, test_user)
        assert token != str(row.id)
        assert row.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
        assert row.token_hash != token

        events = db_session.scalars(
            select(AuditEvent).where(
                AuditEvent.action == AUTH_LOGIN_SUCCEEDED,
                AuditEvent.actor_user_id == test_user.id,
            )
        ).all()
        assert len(events) == 1
        assert events[0].resource_id == str(row.id)
        assert events[0].resource_id != token

        # The internal correlation ID is not a session credential.
        client.cookies.set("pyrb_session", str(row.id))
        assert client.get("/api/v1/auth/session").status_code == 401


@pytest.mark.db
def test_logout_requires_csrf_for_active_session(
    db_settings: Settings, db_session: SASession, test_user: User
) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        body = _login(client, test_user)
        row = _only_session(db_session, test_user)
        row_id = row.id
        for headers in ({}, {"x-csrf-token": "forged"}):
            rejected = client.post("/api/v1/auth/logout", headers=headers)
            assert rejected.status_code == 403
            assert rejected.json()["code"] == "iam.csrf_invalid"
            assert client.get("/api/v1/auth/session").status_code == 200

        logged_out = client.post(
            "/api/v1/auth/logout",
            headers={"x-csrf-token": body["csrf_token"]},
        )
        assert logged_out.status_code == 204
        assert "pyrb_session" in logged_out.headers["set-cookie"]

    db_session.expire_all()
    row = db_session.get(SessionModel, row_id)
    assert row is not None
    assert row.revoked_at is not None
    events = db_session.scalars(
        select(AuditEvent).where(
            AuditEvent.action == AUTH_LOGOUT,
            AuditEvent.resource_id == str(row_id),
        )
    ).all()
    assert len(events) == 1
    assert events[0].actor_user_id == test_user.id


@pytest.mark.db
def test_expired_session_logout_needs_no_csrf(
    db_settings: Settings, db_session: SASession, test_user: User
) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        _login(client, test_user)
        row = _only_session(db_session, test_user)
        row_id = row.id
        row.idle_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db_session.commit()

        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 204

    db_session.expire_all()
    row = db_session.get(SessionModel, row_id)
    assert row is not None
    assert row.revoked_at is not None
    events = db_session.scalars(
        select(AuditEvent).where(
            AuditEvent.action == AUTH_LOGOUT,
            AuditEvent.resource_id == str(row_id),
        )
    ).all()
    assert len(events) == 1
    assert events[0].actor_user_id == test_user.id


@pytest.mark.db
def test_logout_missing_or_invalid_cookie_is_idempotent(db_settings: Settings) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        missing = client.post("/api/v1/auth/logout")
        assert missing.status_code == 204
        assert "pyrb_session" in missing.headers["set-cookie"]

        client.cookies.set("pyrb_session", "not-a-token")
        invalid = client.post("/api/v1/auth/logout")
        assert invalid.status_code == 204
        assert "pyrb_session" in invalid.headers["set-cookie"]


@pytest.mark.db
def test_logout_unknown_session_is_noop_without_audit(
    db_settings: Settings, db_session: SASession
) -> None:
    unknown_token = str(uuid7())
    app = create_app(db_settings)
    with TestClient(app) as client:
        client.cookies.set("pyrb_session", unknown_token)
        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 204

    events = db_session.scalars(
        select(AuditEvent).where(
            AuditEvent.action == AUTH_LOGOUT,
            AuditEvent.resource_id == unknown_token,
        )
    ).all()
    assert events == []
