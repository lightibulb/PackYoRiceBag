# P1.2-R3 regression: concurrent failed logins must not lose lockout increments.
# Real PostgreSQL, one connection per thread, barrier-synchronized so the attempts
# genuinely overlap. A sequential test cannot prove this property (P0.4 D7).
# Markers: concurrency, db.

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import Barrier, Thread

import pytest
from sqlalchemy import Engine, func, select

from pyrb.modules.iam.application.auth_service import (
    AuthenticationError,
    AuthService,
    hash_password,
    login_source_hash,
)
from pyrb.modules.iam.infrastructure.models import LoginThrottle, User
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

CORRECT = "r3-correct-password"
WRONG = "r3-wrong-password"


def _service(session, max_failed: int) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=max_failed,
        lockout_duration=timedelta(minutes=30),
    )


def _make_user(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        identity = f"r3-{uuid7()}@example.com"
        user = User(
            id=uuid7(),
            login_identity=identity,
            password_hash=hash_password(CORRECT),
            display_name="R3 User",
            is_active=True,
        )
        session.add(user)
        session.commit()
        return factory, identity, user.id
    finally:
        session.close()


def _attempt_once(factory, identity: str, password: str, max_failed: int) -> str:
    session = factory()
    try:
        service = _service(session, max_failed)
        try:
            service.login(identity, password, None, None)
            outcome = "success"
        except AuthenticationError:
            outcome = "rejected"
        session.commit()
        return outcome
    finally:
        session.close()


def _run_concurrent(factory, identity, password, max_failed, attempts):
    barrier = Barrier(attempts)
    errors: list[BaseException] = []
    outcomes: list[str] = []

    def worker() -> None:
        session = factory()
        try:
            barrier.wait(timeout=20)
            service = _service(session, max_failed)
            try:
                service.login(identity, password, None, None)
                outcomes.append("success")
            except AuthenticationError:
                outcomes.append("rejected")
            session.commit()
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [Thread(target=worker) for _ in range(attempts)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=45)
    return errors, outcomes


def _counter(factory, user_id):
    session = factory()
    try:
        row = session.get(LoginThrottle, (user_id, login_source_hash(None)))
        if row is None:
            return 0, None
        return row.failed_login_count, row.locked_until
    finally:
        session.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_scenario_r3_01_concurrent_failures_do_not_lose_increments(db_engine: Engine) -> None:
    attempts = 6
    factory, identity, user_id = _make_user(db_engine)
    errors, outcomes = _run_concurrent(factory, identity, WRONG, 100, attempts)
    assert not errors, errors
    assert outcomes.count("rejected") == attempts
    count, locked_until = _counter(factory, user_id)
    assert count == attempts, f"lost increments: expected {attempts}, stored {count}"
    assert locked_until is None


@pytest.mark.concurrency
@pytest.mark.db
def test_scenario_r3_02_concurrent_failures_hit_threshold_exactly(db_engine: Engine) -> None:
    attempts = 4
    factory, identity, user_id = _make_user(db_engine)
    errors, outcomes = _run_concurrent(factory, identity, WRONG, attempts, attempts)
    assert not errors, errors
    assert outcomes.count("rejected") == attempts
    count, locked_until = _counter(factory, user_id)
    assert count == attempts
    assert locked_until is not None
    assert locked_until > datetime.now(UTC)


@pytest.mark.concurrency
@pytest.mark.db
def test_scenario_r3_03_success_after_concurrent_failures_resets(db_engine: Engine) -> None:
    factory, identity, user_id = _make_user(db_engine)
    errors, _ = _run_concurrent(factory, identity, WRONG, 100, 5)
    assert not errors, errors
    assert _counter(factory, user_id)[0] == 5

    assert _attempt_once(factory, identity, CORRECT, 100) == "success"
    count, locked_until = _counter(factory, user_id)
    assert count == 0
    assert locked_until is None


@pytest.mark.concurrency
@pytest.mark.db
def test_scenario_r3_04_concurrent_failures_after_success_count_from_zero(
    db_engine: Engine,
) -> None:
    factory, identity, user_id = _make_user(db_engine)
    assert _attempt_once(factory, identity, CORRECT, 100) == "success"
    assert _counter(factory, user_id)[0] == 0

    errors, _ = _run_concurrent(factory, identity, WRONG, 100, 5)
    assert not errors, errors
    assert _counter(factory, user_id)[0] == 5


@pytest.mark.concurrency
@pytest.mark.db
def test_scenario_r3_05_locked_account_rejects_concurrent_correct_passwords(
    db_engine: Engine,
) -> None:
    factory, identity, user_id = _make_user(db_engine)
    assert _attempt_once(factory, identity, WRONG, 1) == "rejected"
    assert _counter(factory, user_id)[1] is not None

    errors, outcomes = _run_concurrent(factory, identity, CORRECT, 1, 4)
    assert not errors, errors
    assert outcomes.count("rejected") == 4
    assert outcomes.count("success") == 0

    session = factory()
    try:
        total = session.execute(
            select(func.count()).select_from(SessionModel).where(SessionModel.user_id == user_id)
        ).scalar_one()
        assert total == 0
    finally:
        session.close()
