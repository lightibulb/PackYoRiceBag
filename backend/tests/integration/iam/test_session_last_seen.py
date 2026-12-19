# Regression tests for P1.2-R9: last_seen must be monotonic under out-of-order commits.
# Real PostgreSQL required. Marker db.

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import Barrier, Thread

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.auth_service import AuthService, hash_password
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "last-seen-password"


def _login(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    user = User(
        id=uuid7(),
        login_identity=f"seen-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="Seen User",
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
    sess, _, _, _ = service.login(user.login_identity, PASSWORD, None, None)
    session.commit()
    return factory, session, sess.id


@pytest.mark.db
def test_newer_timestamp_advances_last_seen(db_engine: Engine) -> None:
    _factory, session, session_id = _login(db_engine)
    try:
        repo = SessionRepository(session)
        before = session.get(SessionModel, session_id)
        assert before is not None
        newer = before.last_seen_at + timedelta(minutes=5)
        repo.update_last_seen(session_id, newer, newer + timedelta(hours=2))
        session.commit()
        session.refresh(before)
        assert before.last_seen_at == newer
    finally:
        session.close()


@pytest.mark.db
def test_older_timestamp_cannot_move_last_seen_backwards(db_engine: Engine) -> None:
    _factory, session, session_id = _login(db_engine)
    try:
        repo = SessionRepository(session)
        row = session.get(SessionModel, session_id)
        assert row is not None
        newer = row.last_seen_at + timedelta(minutes=10)
        newer_idle = newer + timedelta(hours=2)
        repo.update_last_seen(session_id, newer, newer_idle)
        session.commit()

        older = newer - timedelta(minutes=9)
        repo.update_last_seen(session_id, older, older + timedelta(hours=2))
        session.commit()

        session.refresh(row)
        assert row.last_seen_at == newer
        assert row.idle_expires_at == newer_idle
    finally:
        session.close()


@pytest.mark.db
def test_equal_timestamp_is_a_safe_no_op(db_engine: Engine) -> None:
    _factory, session, session_id = _login(db_engine)
    try:
        repo = SessionRepository(session)
        row = session.get(SessionModel, session_id)
        assert row is not None
        stamp = row.last_seen_at + timedelta(minutes=3)
        idle = stamp + timedelta(hours=2)
        repo.update_last_seen(session_id, stamp, idle)
        session.commit()
        repo.update_last_seen(session_id, stamp, idle)
        session.commit()
        session.refresh(row)
        assert row.last_seen_at == stamp
        assert row.idle_expires_at == idle
    finally:
        session.close()


@pytest.mark.db
def test_concurrent_updates_preserve_the_maximum_timestamp(db_engine: Engine) -> None:
    factory, session, session_id = _login(db_engine)
    try:
        base = session.get(SessionModel, session_id)
        assert base is not None
        anchor = base.last_seen_at
    finally:
        session.close()

    offsets = [1, 9, 3, 7, 5]
    barrier = Barrier(len(offsets))
    errors: list[BaseException] = []

    def worker(minutes: int) -> None:
        local = factory()
        try:
            barrier.wait(timeout=30)
            stamp = anchor + timedelta(minutes=minutes)
            SessionRepository(local).update_last_seen(session_id, stamp, stamp + timedelta(hours=2))
            local.commit()
        except BaseException as exc:
            errors.append(exc)
        finally:
            local.close()

    threads = [Thread(target=worker, args=(m,)) for m in offsets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert not errors, errors
    expected = anchor + timedelta(minutes=max(offsets))
    verify = factory()
    try:
        row = verify.get(SessionModel, session_id)
        assert row is not None
        assert row.last_seen_at == expected
        assert row.idle_expires_at == expected + timedelta(hours=2)
    finally:
        verify.close()


@pytest.mark.db
def test_expired_session_still_rejected_after_monotonic_update(db_engine: Engine) -> None:
    _factory, session, session_id = _login(db_engine)
    try:
        row = session.get(SessionModel, session_id)
        assert row is not None
        row.idle_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
        stale = datetime.now(UTC) - timedelta(minutes=30)
        SessionRepository(session).update_last_seen(session_id, stale, stale + timedelta(hours=2))
        session.commit()
        session.refresh(row)
        assert row.idle_expires_at < datetime.now(UTC)
    finally:
        session.close()
