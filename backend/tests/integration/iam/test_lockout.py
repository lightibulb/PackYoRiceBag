# Integration tests for failed-login lockout. Requires real PostgreSQL.
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, select

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import (
    AccountLockedError,
    AuthenticationError,
    AuthService,
    hash_password,
    login_source_hash,
)
from pyrb.modules.iam.application.commands.auth import handle_login
from pyrb.modules.iam.infrastructure.models import LoginThrottle, User
from pyrb.platform.audit.catalogue import AUTH_ACCOUNT_LOCKED
from pyrb.platform.audit.models import AuditEvent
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


def _throttle(session, identity: str, ip_address: str | None = None) -> LoginThrottle | None:
    session.expire_all()
    stmt = (
        select(LoginThrottle)
        .join(User, User.id == LoginThrottle.user_id)
        .where(
            User.login_identity == identity,
            LoginThrottle.source_hash == login_source_hash(ip_address),
        )
    )
    return session.execute(stmt).scalar_one_or_none()


@pytest.mark.db
def test_failed_login_increments_counter(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    try:
        with pytest.raises(AuthenticationError) as exc_info:
            service.login(identity, "wrong", None, None)
        assert not isinstance(exc_info.value, AccountLockedError)
        session.commit()
        row = _throttle(session, identity)
        assert row is not None
        assert row.failed_login_count == 1
        assert row.locked_until is None
    finally:
        session.close()


@pytest.mark.db
def test_below_threshold_failures_do_not_raise_account_locked(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    try:
        for _ in range(2):
            with pytest.raises(AuthenticationError) as exc_info:
                service.login(identity, "wrong", None, None)
            assert not isinstance(exc_info.value, AccountLockedError)
        session.commit()
        row = _throttle(session, identity)
        assert row is not None
        assert row.failed_login_count == 2
        assert row.locked_until is None
    finally:
        session.close()


@pytest.mark.db
def test_threshold_failure_raises_account_locked(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    try:
        for _ in range(2):
            with pytest.raises(AuthenticationError) as exc_info:
                service.login(identity, "wrong", None, None)
            assert not isinstance(exc_info.value, AccountLockedError)

        with pytest.raises(AccountLockedError):
            service.login(identity, "wrong", None, None)
        session.commit()
        row = _throttle(session, identity)
        assert row is not None
        assert row.failed_login_count == 3
        assert row.locked_until is not None
    finally:
        session.close()


@pytest.mark.db
def test_lock_event_is_emitted_only_when_threshold_is_crossed(db_engine: Engine) -> None:
    session, _service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    security = SecuritySettings(lockout_max_failed_attempts=3, lockout_duration_minutes=15)
    try:
        for expected_lock_events in (0, 0, 1):
            with pytest.raises(AuthenticationError):
                handle_login(
                    session,
                    security,
                    login_identity=identity,
                    password="wrong",
                    user_agent=None,
                    ip_address=None,
                )
            events = (
                session.execute(select(AuditEvent).where(AuditEvent.action == AUTH_ACCOUNT_LOCKED))
                .scalars()
                .all()
            )
            assert len(events) == expected_lock_events

        # An attempt against an already-locked source is generic and must not
        # emit a second lock event.
        with pytest.raises(AuthenticationError) as exc_info:
            handle_login(
                session,
                security,
                login_identity=identity,
                password="wrong",
                user_agent=None,
                ip_address=None,
            )
        assert not isinstance(exc_info.value, AccountLockedError)
        events = (
            session.execute(select(AuditEvent).where(AuditEvent.action == AUTH_ACCOUNT_LOCKED))
            .scalars()
            .all()
        )
        assert len(events) == 1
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
        row = _throttle(session, identity)
        assert row is not None
        assert row.failed_login_count == 3
        assert row.locked_until is not None
    finally:
        session.close()


@pytest.mark.db
def test_locked_source_rejects_correct_password(db_engine: Engine) -> None:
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
        _, _, _, user = service.login(identity, CORRECT, None, None)
        session.commit()
        assert user.id is not None
        assert _throttle(session, identity) is None
    finally:
        session.close()


@pytest.mark.db
def test_source_lockout_does_not_deny_other_sources(db_engine: Engine) -> None:
    """P11C-10: locking one source must not globally lock the account."""
    session, service, identity = _setup(db_engine, max_failed=3, lock_minutes=15)
    attacker = "203.0.113.10"
    legitimate = "198.51.100.20"
    try:
        for _ in range(3):
            with pytest.raises(AuthenticationError):
                service.login(identity, "wrong", None, attacker)
        session.commit()
        attacker_row = _throttle(session, identity, attacker)
        assert attacker_row is not None
        assert attacker_row.failed_login_count == 3
        assert attacker_row.locked_until is not None

        # The legitimate source still authenticates and gets its own session.
        sess, token, csrf, user = service.login(identity, CORRECT, None, legitimate)
        session.commit()
        assert sess.user_id == user.id
        assert token and csrf

        # The attacker source remains locked even after correct credentials.
        with pytest.raises(AuthenticationError):
            service.login(identity, CORRECT, None, attacker)
        session.rollback()
        remaining = _throttle(session, identity, attacker)
        assert remaining is not None
        assert remaining.locked_until is not None
        assert _throttle(session, identity, legitimate) is None
    finally:
        session.close()


@pytest.mark.db
def test_expired_source_lock_grants_fresh_window(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=2, lock_minutes=15)
    source = "192.0.2.44"
    try:
        for _ in range(2):
            with pytest.raises(AuthenticationError):
                service.login(identity, "wrong", None, source)
        session.commit()
        row = _throttle(session, identity, source)
        assert row is not None
        assert row.locked_until is not None
        row.locked_until = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()

        with pytest.raises(AuthenticationError):
            service.login(identity, "wrong", None, source)
        session.commit()
        fresh = _throttle(session, identity, source)
        assert fresh is not None
        assert fresh.failed_login_count == 1
        assert fresh.locked_until is None
    finally:
        session.close()


@pytest.mark.db
def test_ipv6_source_variants_share_one_throttle_bucket(db_engine: Engine) -> None:
    session, service, identity = _setup(db_engine, max_failed=2, lock_minutes=15)
    try:
        with pytest.raises(AuthenticationError):
            service.login(identity, "wrong", None, "2001:db8::1")
        session.commit()
        with pytest.raises(AccountLockedError):
            service.login(identity, "wrong", None, "2001:0db8:0:0:0:0:0:1")
        session.commit()
        assert _throttle(session, identity, "2001:db8::1") is not None
    finally:
        session.close()
