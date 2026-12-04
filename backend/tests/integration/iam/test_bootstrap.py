# Integration tests for the IAM bootstrap command (P1.1c). Requires real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.auth_service import hasher
from pyrb.modules.iam.bootstrap import bootstrap_first_user
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


@pytest.mark.db
def test_bootstrap_creates_then_is_idempotent(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    login_identity = f"boot-{uuid7()}@example.com"

    first = bootstrap_first_user(factory, login_identity, "first-password", "Bootstrap User")
    second = bootstrap_first_user(factory, login_identity, "second-password", "Bootstrap User")

    assert first == "created"
    assert second == "exists"

    session = factory()
    try:
        user = UserRepository(session).get_by_login_identity(login_identity)
        assert user is not None
        # The password must NOT have been overwritten by the second call.
        hasher.verify(user.password_hash, "first-password")
    finally:
        session.close()
