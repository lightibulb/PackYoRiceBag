# F1 regression: advisory-lock ownership across PHYSICAL connection turnover.
# Real PostgreSQL. Asserts backend PIDs, not Python Session identity.
from __future__ import annotations

import pytest
from sqlalchemy import text

from pyrb.modules.mdm.application.import_errors import (
    ImportBusyError,
    ImportLockOwnershipError,
)
from pyrb.modules.mdm.application.import_locks import advisory_key, import_job_lock
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.concurrency, pytest.mark.timeout(120)]


def _pid(session) -> int:
    return int(session.execute(text("SELECT pg_backend_pid()")).scalar_one())


def _try(engine, key: int) -> bool:
    with engine.connect() as conn:
        got = bool(conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar_one())
        if got:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
        conn.commit()
        return got


def test_key_is_stable_and_in_signed_bigint_range() -> None:
    job = uuid7()
    assert advisory_key(job) == advisory_key(job)
    assert -(2**63) <= advisory_key(job) < 2**63
    assert advisory_key(job) != advisory_key(uuid7())


def test_lock_survives_delegated_commits_and_pool_turnover(db_engine) -> None:
    """The work Session commits repeatedly; the lock must stay held."""
    factory = create_session_factory(db_engine)
    job = uuid7()
    key = advisory_key(job)
    session = factory()
    try:
        with import_job_lock(session, job) as handle:
            # The lock lives on its OWN physical connection.
            assert handle.backend_pid != _pid(session)
            for _ in range(5):
                session.execute(text("SELECT 1"))
                session.commit()  # returns the work connection to the pool
            assert _try(db_engine, key) is False
            # Force turnover: occupy the pool so the next checkout is a NEW
            # physical connection, then confirm the lock is still held.
            holders = []
            size = getattr(db_engine.pool, "size", None)
            if callable(size):
                for _ in range(size()):
                    holder = factory()
                    holder.execute(text("SELECT 1"))
                    holders.append(holder)
                try:
                    assert _pid(session) != handle.backend_pid
                    assert _try(db_engine, key) is False
                finally:
                    for holder in holders:
                        holder.rollback()
                        holder.close()
        # Released, and the pooled connections carry no stale lock.
        assert _try(db_engine, key) is True
    finally:
        session.close()


def test_second_worker_is_busy_and_different_job_is_not(db_engine) -> None:
    factory = create_session_factory(db_engine)
    job_a, job_b = uuid7(), uuid7()
    session = factory()
    try:
        with import_job_lock(session, job_a):
            with pytest.raises(ImportBusyError), import_job_lock(session, job_a):
                pass
            with import_job_lock(session, job_b):
                pass
    finally:
        session.close()
    assert _try(db_engine, advisory_key(job_a)) is True
    assert _try(db_engine, advisory_key(job_b)) is True


def test_lock_released_when_body_raises(db_engine) -> None:
    factory = create_session_factory(db_engine)
    job = uuid7()
    session = factory()
    try:
        with pytest.raises(RuntimeError), import_job_lock(session, job):
            session.execute(text("SELECT 1"))
            session.commit()
            raise RuntimeError("execution blew up")
        assert _try(db_engine, advisory_key(job)) is True
        # Repeated attempt after failure still works.
        with import_job_lock(session, job):
            pass
        assert _try(db_engine, advisory_key(job)) is True
    finally:
        session.close()


def test_unlock_failure_invalidates_connection(db_engine, monkeypatch) -> None:
    """If unlock does not return True the connection must NOT go back to the pool.

    Simulated by making the release statement report False. This is a real
    failure mode (ownership lost), not test-only production behaviour: the
    production code path is unchanged and is what asserts the invariant.
    """
    from sqlalchemy import Connection

    factory = create_session_factory(db_engine)
    job = uuid7()
    session = factory()
    real_execute = Connection.execute
    state = {"invalidated": False}
    real_invalidate = Connection.invalidate

    def fake_execute(self, statement, parameters=None, *a, **kw):
        text_sql = str(statement)
        if "pg_advisory_unlock" in text_sql:
            return real_execute(self, text("SELECT false"), *a, **kw)
        return real_execute(self, statement, parameters, *a, **kw)

    def fake_invalidate(self, *a, **kw):
        state["invalidated"] = True
        return real_invalidate(self, *a, **kw)

    monkeypatch.setattr(Connection, "execute", fake_execute)
    monkeypatch.setattr(Connection, "invalidate", fake_invalidate)
    try:
        with pytest.raises(ImportLockOwnershipError), import_job_lock(session, job):
            pass
        assert state["invalidated"] is True
    finally:
        monkeypatch.undo()
        session.close()
