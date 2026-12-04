# Integration tests for failed-login lockout. Requires real PostgreSQL.
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.auth_service import (
    AuthenticationError,
    AuthService,
    hash_password,
)
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

CORRECT = "correct-password"


def _setup(db_engine: Engine, max_failed: int, lock_minutes: int):
    factory = create_session_factory(db_engine)
    session = factory()
    identity = f"lock-{uuid7()}@example.com"
    user = User(
        id=uuid7(),
        login_identity=identity,
        password_hash=hash_password(CORRECT),
        display_name="Lock User",
        is_active=True,
    )
    session.add(user)
    session.commit()
    service = AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=max_failed,
        lockout_duration=timedelta(minutes=lock_minutes),
    )
    return session, service, identity


@pytest.mark.db
def test_failed_login_increments_counter(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    try:
        with pytest.raises(AuthenticationError):
            service.login(identity, "wrong", None, None)
        session.commit()
        user = session.query(User).filter(User.login_identity == identity).one()
        assert user.failed_login_count == 1
        assert user.locked_until is None
    finally:
        session.close()


@pytest.mark.db
def test_lockout_after_max_failures(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    try:
        for _ in range(3):
            with pytest.raises(AuthenticationError):
                service.login(identity, "wrong", None, None)
        session.commit()
        user = session.query(User).filter(User.login_identity == identity).one()
        assert user.failed_login_count == 3
        assert user.locked_until is not None
    finally:
        session.close()


@pytest.mark.db
def test_locked_account_rejects_correct_password(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=1, lock_minutes=60)
    try:
        with pytest.raises(AuthenticationError):
            service.login(identity, "wrong", None, None)
        session.commit()
        with pytest.raises(AuthenticationError):
            service.login(identity, CORRECT, None, None)
    finally:
        session.close()


@pytest.mark.db
def test_successful_login_resets_counter(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=5, lock_minutes=15)
    try:
        with pytest.raises(AuthenticationError):
            service.login(identity, "wrong", None, None)
        session.commit()
        _, _, user = service.login(identity, CORRECT, None, None)
        session.commit()
        assert user.failed_login_count == 0
        assert user.locked_until is None
    finally:
        session.close()
