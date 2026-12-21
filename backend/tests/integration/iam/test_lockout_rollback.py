# P1.2-R3 transaction-safety regression: a failure late in the success path must not
# persist the counter reset. Fault injection on a collaborator, not on PostgreSQL.
# Marker db.

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.auth_service import (
    AuthenticationError,
    AuthService,
    hash_password,
    login_source_hash,
)
from pyrb.modules.iam.infrastructure.models import LoginThrottle, User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

CORRECT = "r3rb-correct-password"
WRONG = "r3rb-wrong-password"


@pytest.mark.db
def test_rollback_after_counter_reset_leaves_state_untouched(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    identity = f"r3rb-{uuid7()}@example.com"
    try:
        user = User(
            id=uuid7(),
            login_identity=identity,
            password_hash=hash_password(CORRECT),
            display_name="R3 Rollback User",
            is_active=True,
        )
        session.add(user)
        session.commit()
        user_id = user.id

        service = AuthService(
            session,
            idle_timeout=timedelta(hours=2),
            absolute_timeout=timedelta(days=7),
            max_failed_attempts=100,
            lockout_duration=timedelta(minutes=30),
        )
        for _ in range(2):
            with pytest.raises(AuthenticationError):
                service.login(identity, WRONG, None, None)
            session.commit()

        before = session.get(LoginThrottle, (user_id, login_source_hash(None)))
        assert before is not None
        assert before.failed_login_count == 2

        def _boom(self, sess):
            raise RuntimeError("injected session-persist failure")

        monkeypatch.setattr(SessionRepository, "add", _boom)

        with pytest.raises(RuntimeError):
            service.login(identity, CORRECT, None, None)
        session.rollback()
    finally:
        session.close()

    verify = factory()
    try:
        row = verify.get(LoginThrottle, (user_id, login_source_hash(None)))
        assert row is not None
        assert row.failed_login_count == 2
    finally:
        verify.close()
