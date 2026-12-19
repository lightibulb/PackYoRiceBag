# Batch B1/B2. Real PostgreSQL, one connection per thread. Markers concurrency, db.
#
# Ordering uses threading Events, never sleeps. The wrapper only PAUSES a real
# repository call; PostgreSQL locking semantics are not replaced.
from __future__ import annotations

from datetime import timedelta
from threading import Event, Thread, current_thread

import pytest
from sqlalchemy import Engine, text

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.auth_service import (
    AuthService,
    SessionExpiredError,
    hash_password,
)
from pyrb.modules.iam.application.commands import auth, platform_users
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "b1-session-password"


def _service(session) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=100,
        lockout_duration=timedelta(minutes=1),
    )


def _new_user(session) -> User:
    user = User(
        id=uuid7(),
        login_identity=f"b1-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="B1 User",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        user = _new_user(session)
        sess, session_token, csrf_token, _ = _service(session).login(
            user.login_identity, PASSWORD, None, None
        )
        session.commit()
        return factory, user.id, sess.id, session_token, csrf_token
    finally:
        session.close()


def _platform_actor(factory) -> object:
    """A REAL iam.user: audit.event.actor_user_id has a foreign key to it."""
    session = factory()
    try:
        return _new_user(session).id
    finally:
        session.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_logout_committing_before_the_lock_rejects_the_delayed_request(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1: the decision must use the row observed UNDER the lock.

    PAUSE BEFORE ANY LOCK: the validator is stopped right after its unlocked
    pre-read, holding no row lock, so the competing logout can commit
    unimpeded. Pausing inside the critical section would make the ordering
    depend on lock contention rather than on the intended sequence.
    """
    factory, _user_id, _session_id, session_token, csrf_token = _seed(db_engine)
    reached, release = Event(), Event()
    outcome: list[str] = []
    errors: list[BaseException] = []
    logout_errors: list[BaseException] = []

    original = SessionRepository.get_by_token_hash

    def paused(self, token_hash):
        row = original(self, token_hash)
        # Logout now resolves the same hashed token; only the validator's
        # unlocked pre-read is paused, never the competing logout worker.
        if current_thread().name != "validator":
            return row
        reached.set()
        if not release.wait(timeout=40):
            raise RuntimeError("release timed out")
        return row

    monkeypatch.setattr(SessionRepository, "get_by_token_hash", paused)

    def validator() -> None:
        session = factory()
        try:
            _service(session).validate_session(session_token, None, False)
            outcome.append("accepted")
        except SessionExpiredError:
            outcome.append("rejected")
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    def logout_worker() -> None:
        session = factory()
        try:
            auth.handle_logout(
                session,
                SecuritySettings(),
                session_token=session_token,
                csrf_token=csrf_token,
            )
        except BaseException as exc:
            logout_errors.append(exc)
        finally:
            session.close()

    tv = Thread(target=validator, name="validator")
    tv.start()
    tl = None
    try:
        got_there = reached.wait(timeout=20)
        if got_there:
            tl = Thread(target=logout_worker)
            tl.start()
            tl.join(timeout=25)
    finally:
        release.set()
    tv.join(timeout=45)
    if tl is not None:
        tl.join(timeout=45)

    if tl is not None and tl.is_alive():
        with db_engine.connect() as conn:
            waits = conn.execute(
                text(
                    "SELECT pid, state, wait_event_type, wait_event, left(query, 100) "
                    "FROM pg_stat_activity "
                    "WHERE datname = current_database() AND state <> 'idle' "
                    "ORDER BY pid"
                )
            ).all()
        raise AssertionError(f"logout did not complete; backend waits: {waits}")

    assert not errors, f"validator raised: {errors!r}"
    assert not logout_errors, f"logout raised: {logout_errors!r}"
    assert got_there, "validator never reached the pre-read"
    assert outcome == ["rejected"], "a session revoked before the lock was accepted"


@pytest.mark.concurrency
@pytest.mark.db
def test_validation_completing_before_logout_is_accepted_then_next_is_rejected(
    db_engine: Engine,
) -> None:
    factory, _user_id, _session_id, session_token, csrf_token = _seed(db_engine)
    first = factory()
    try:
        user, _ = _service(first).validate_session(session_token, None, False)
        assert user.is_active
        first.commit()
    finally:
        first.close()

    logout = factory()
    try:
        auth.handle_logout(
            logout,
            SecuritySettings(),
            session_token=session_token,
            csrf_token=csrf_token,
        )
    finally:
        logout.close()

    second = factory()
    try:
        with pytest.raises(SessionExpiredError):
            _service(second).validate_session(session_token, None, False)
    finally:
        second.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_update_last_seen_cannot_revive_a_revoked_session(db_engine: Engine) -> None:
    factory, _user_id, session_id, session_token, csrf_token = _seed(db_engine)

    logout = factory()
    try:
        auth.handle_logout(
            logout,
            SecuritySettings(),
            session_token=session_token,
            csrf_token=csrf_token,
        )
    finally:
        logout.close()

    session = factory()
    try:
        row = session.get(SessionModel, session_id)
        assert row is not None
        before = row.last_seen_at
        newer = before + timedelta(minutes=30)
        locked = SessionRepository(session).update_last_seen(
            session_id, newer, newer + timedelta(hours=2)
        )
        session.commit()
        assert locked is not None, "update_last_seen must return the locked row"
        assert locked.revoked_at is not None
        assert locked.last_seen_at == before
    finally:
        session.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_deactivation_and_logout_do_not_deadlock(db_engine: Engine) -> None:
    factory, user_id, session_id, session_token, csrf_token = _seed(db_engine)
    actor_id = _platform_actor(factory)
    errors: list[BaseException] = []
    start = Event()

    def logout_worker() -> None:
        session = factory()
        try:
            start.wait(timeout=20)
            auth.handle_logout(
                session,
                SecuritySettings(),
                session_token=session_token,
                csrf_token=csrf_token,
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    def deactivate_worker() -> None:
        session = factory()
        try:
            start.wait(timeout=20)
            ctx = PlatformContext(
                user_id=actor_id,
                permissions=frozenset({catalogue.PLATFORM_USERS_DEACTIVATE}),
            )
            platform_users.handle_platform_set_user_active(
                session, ctx, user_id=user_id, active=False
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [Thread(target=logout_worker), Thread(target=deactivate_worker)]
    for t in threads:
        t.start()
    start.set()
    for t in threads:
        t.join(timeout=45)

    assert not any(t.is_alive() for t in threads), "a worker hung: probable deadlock"
    assert not errors, errors

    verify = factory()
    try:
        assert verify.get(User, user_id).is_active is False
        assert verify.get(SessionModel, session_id).revoked_at is not None
    finally:
        verify.close()
