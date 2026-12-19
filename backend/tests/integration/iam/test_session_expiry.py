# Integration tests for session expiry and revocation (P1.1c). Requires real PostgreSQL.
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import (
    AuthService,
    SessionExpiredError,
    hash_password,
)
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


@pytest.fixture
def auth_user(db_engine: Engine) -> User:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        user = User(
            id=uuid7(),
            login_identity=f"expiry-{uuid7()}@example.com",
            password_hash=hash_password("expiry-password"),
            display_name="Expiry User",
            is_active=True,
        )
        session.add(user)
        session.commit()
        return user
    finally:
        session.close()


def _make_service(db_engine: Engine) -> tuple[AuthService, SASession]:
    factory = create_session_factory(db_engine)
    session = factory()
    service = AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=100,
        lockout_duration=timedelta(minutes=1),
    )
    return service, session


@pytest.mark.db
def test_idle_expired_session_is_rejected(db_engine: Engine, auth_user: User) -> None:
    service, session = _make_service(db_engine)
    try:
        sess, token, _, _ = service.login(auth_user.login_identity, "expiry-password", None, None)
        session.commit()
        sess.idle_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
        with pytest.raises(SessionExpiredError):
            service.validate_session(token, None, False)
    finally:
        session.close()


@pytest.mark.db
def test_revoked_session_is_rejected(db_engine: Engine, auth_user: User) -> None:
    service, session = _make_service(db_engine)
    try:
        sess, token, _, _ = service.login(auth_user.login_identity, "expiry-password", None, None)
        session.commit()
        service.logout(sess.id)
        session.commit()
        with pytest.raises(SessionExpiredError):
            service.validate_session(token, None, False)
    finally:
        session.close()


@pytest.mark.db
def test_revocation_is_visible_before_commit(db_engine: Engine, auth_user: User) -> None:
    """Regression: a bulk UPDATE left the identity map stale, hiding revocation."""
    service, session = _make_service(db_engine)
    try:
        sess, _, _, _ = service.login(auth_user.login_identity, "expiry-password", None, None)
        session.commit()
        service.logout(sess.id)
        assert sess.revoked_at is not None
    finally:
        session.close()


@pytest.mark.db
def test_second_logout_preserves_first_revocation_instant(
    db_engine: Engine, auth_user: User
) -> None:
    service, session = _make_service(db_engine)
    try:
        sess, _, _, _ = service.login(auth_user.login_identity, "expiry-password", None, None)
        session.commit()
        service.logout(sess.id)
        session.commit()
        first = sess.revoked_at
        assert first is not None
        service.logout(sess.id)
        session.commit()
        assert sess.revoked_at == first
    finally:
        session.close()
