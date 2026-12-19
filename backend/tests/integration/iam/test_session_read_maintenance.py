# P11C-07 regression: a read-only request must persist expiry-driven revocation.
# Requires real PostgreSQL. Marker db.

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine

from pyrb.config import SecuritySettings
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
