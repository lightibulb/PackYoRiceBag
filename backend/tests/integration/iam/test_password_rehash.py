# Argon2 parameter rehash integration regressions. Real PostgreSQL required.
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import Engine

from pyrb.modules.iam.application.auth_service import (
    AuthenticationError,
    AuthService,
    hash_password,
    hasher,
    login_source_hash,
)
from pyrb.modules.iam.infrastructure.models import LoginThrottle, User
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "rehash-correct-password"
_LEGACY_HASHER = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


def _service(session) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=100,
        lockout_duration=timedelta(minutes=15),
    )


def _legacy_user(identity: str, *, active: bool = True) -> User:
    return User(
        id=uuid7(),
        login_identity=identity,
        password_hash=_LEGACY_HASHER.hash(PASSWORD),
        display_name="Rehash User",
        is_active=active,
    )


def _persisted_hash(factory, user_id) -> str:
    verify = factory()
    try:
        row = verify.get(User, user_id)
        assert row is not None
        return row.password_hash
    finally:
        verify.close()


@pytest.mark.db
def test_successful_login_rehashes_legacy_argon2_hash(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        user = _legacy_user(f"rehash-{uuid7()}@example.com")
        legacy_hash = user.password_hash
        assert hasher.check_needs_rehash(legacy_hash)
        session.add(user)
        session.commit()

        _, _, _, logged_in = _service(session).login(user.login_identity, PASSWORD, None, None)
        session.commit()
        assert logged_in.password_hash != legacy_hash
        assert hasher.verify(logged_in.password_hash, PASSWORD)
        assert not hasher.check_needs_rehash(logged_in.password_hash)
        persisted = _persisted_hash(factory, user.id)
        assert persisted == logged_in.password_hash
        assert persisted != legacy_hash
    finally:
        session.close()


@pytest.mark.db
def test_failed_login_does_not_rehash_inactive_or_locked_user(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        inactive = _legacy_user(f"inactive-{uuid7()}@example.com", active=False)
        locked = _legacy_user(f"locked-{uuid7()}@example.com")
        session.add_all([inactive, locked])
        session.flush()  # users must exist before the throttle row (FK)
        session.add(
            LoginThrottle(
                user_id=locked.id,
                source_hash=login_source_hash(None),
                failed_login_count=1,
                locked_until=datetime.now(UTC) + timedelta(minutes=15),
            )
        )
        session.commit()
        inactive_hash = inactive.password_hash
        locked_hash = locked.password_hash

        with pytest.raises(AuthenticationError):
            _service(session).login(inactive.login_identity, PASSWORD, None, None)
        session.rollback()
        with pytest.raises(AuthenticationError):
            _service(session).login(locked.login_identity, PASSWORD, None, None)
        session.rollback()
        with pytest.raises(AuthenticationError):
            _service(session).login(inactive.login_identity, "wrong-password", None, None)
        session.rollback()

        assert _persisted_hash(factory, inactive.id) == inactive_hash
        assert _persisted_hash(factory, locked.id) == locked_hash
    finally:
        session.close()


@pytest.mark.db
def test_stale_rehash_cannot_overwrite_concurrent_rehash(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        user = _legacy_user(f"race-rehash-{uuid7()}@example.com")
        legacy_hash = user.password_hash
        session.add(user)
        session.commit()
        concurrent_hash = hash_password(PASSWORD)
        original = UserRepository.get_by_id_for_update

        def racing_lock(self, user_id):
            other = factory()
            try:
                current = other.get(User, user_id)
                assert current is not None
                current.password_hash = concurrent_hash
                other.commit()
            finally:
                other.close()
            return original(self, user_id)

        monkeypatch.setattr(UserRepository, "get_by_id_for_update", racing_lock)
        _, _, _, logged_in = _service(session).login(user.login_identity, PASSWORD, None, None)
        session.commit()
        assert legacy_hash != concurrent_hash
        assert logged_in.password_hash == concurrent_hash
        assert _persisted_hash(factory, user.id) == concurrent_hash
    finally:
        session.close()
