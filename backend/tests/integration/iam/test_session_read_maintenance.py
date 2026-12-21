# P11C-07/P11C-12 regressions: a read-only request must persist expiry-driven
# revocation, but a successful read-only request must not persist an idle-expiry
# extension (accepted product decision). Only successful writes slide expiry.
# Requires real PostgreSQL. Marker db.

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session as SASession

from pyrb.config import SecuritySettings, Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import (
    AuthService,
    SessionExpiredError,
    hash_password,
)
from pyrb.modules.iam.application.commands.session import handle_validate_session
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "read-password"


@pytest.mark.db
def test_read_only_expiry_persists_revocation(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    security = SecuritySettings()

    try:
        user = User(
            id=uuid7(),
            login_identity=f"read-{uuid7()}@example.com",
            password_hash=hash_password("read-password"),
            display_name="Read User",
            is_active=True,
        )
        session.add(user)
        session.commit()

        service = AuthService(
            session,
            idle_timeout=timedelta(hours=2),
            absolute_timeout=timedelta(days=7),
            max_failed_attempts=100,
            lockout_duration=timedelta(minutes=1),
        )
        sess, session_token, _, _ = service.login(
            user.login_identity,
            "read-password",
            None,
            None,
        )
        session.commit()

        sess.idle_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
        session_id = sess.id

        with pytest.raises(SessionExpiredError):
            handle_validate_session(
                session,
                security,
                session_token=session_token,
                csrf_token=None,
                is_state_changing=False,
            )
    finally:
        session.close()

    verify = factory()
    try:
        row = verify.get(SessionModel, session_id)
        assert row is not None
        assert row.revoked_at is not None
    finally:
        verify.close()


@pytest.mark.db
def test_read_only_get_does_not_persist_idle_extension(
    db_settings: Settings, db_session: SASession
) -> None:
    user = User(
        id=uuid7(),
        login_identity=f"read-http-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="Read HTTP User",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    app = create_app(db_settings)
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"login_identity": user.login_identity, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text

        db_session.expire_all()
        rows = db_session.scalars(select(SessionModel).where(SessionModel.user_id == user.id)).all()
        assert len(rows) == 1
        row = rows[0]
        session_id = row.id
        baseline_seen = datetime.now(UTC) - timedelta(minutes=30)
        baseline_idle = baseline_seen + timedelta(hours=2)
        row.last_seen_at = baseline_seen
        row.idle_expires_at = baseline_idle
        db_session.commit()

        # GET is read-only; HEAD and OPTIONS take the same
        # is_state_changing=False path in require_authenticated.
        response = client.get("/api/v1/auth/session")
        assert response.status_code == 200

    db_session.expire_all()
    persisted = db_session.get(SessionModel, session_id)
    assert persisted is not None
    assert persisted.last_seen_at == baseline_seen
    assert persisted.idle_expires_at == baseline_idle


@pytest.mark.db
def test_successful_state_changing_validation_slides_idle_after_commit(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    security = SecuritySettings()
    session_id = None
    baseline_seen = datetime.now(UTC) - timedelta(minutes=30)
    baseline_idle = baseline_seen + timedelta(hours=2)
    try:
        user = User(
            id=uuid7(),
            login_identity=f"write-http-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Write HTTP User",
            is_active=True,
        )
        session.add(user)
        session.commit()

        service = AuthService(
            session,
            idle_timeout=timedelta(hours=2),
            absolute_timeout=timedelta(days=7),
            max_failed_attempts=100,
            lockout_duration=timedelta(minutes=1),
        )
        sess, session_token, csrf_token, _ = service.login(
            user.login_identity, PASSWORD, None, None
        )
        session.commit()
        session_id = sess.id
        sess.last_seen_at = baseline_seen
        sess.idle_expires_at = baseline_idle
        session.commit()

        # Successful state-changing validation is committed by its command
        # handler, carrying the sliding-expiry update with it (P11C-09).
        handle_validate_session(
            session,
            security,
            session_token=session_token,
            csrf_token=csrf_token,
            is_state_changing=True,
        )
        session.commit()
    finally:
        session.close()

    assert session_id is not None
    verify = factory()
    try:
        row = verify.get(SessionModel, session_id)
        assert row is not None
        assert row.last_seen_at > baseline_seen
        assert row.idle_expires_at > baseline_idle
    finally:
        verify.close()
