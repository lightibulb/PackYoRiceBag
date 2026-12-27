"""F03 scenarios B, C, E — deterministic PostgreSQL race proofs.

Waiting is done by polling an OBSERVABLE condition (a backend waiting on a lock),
never by an arbitrary sleep. If the condition never occurs the test FAILS loudly
rather than silently passing.
"""

from __future__ import annotations

import time
from threading import Barrier, Event, Thread

import pytest
from sqlalchemy import select, text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import categories, imports
from pyrb.modules.mdm.application.import_errors import ImportBusyError, ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(180)]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
TOLERATED = (ImportStateError, ImportBusyError)


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-16:].upper()}"


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"race-{uuid7()}@example.com",
            password_hash=hash_password("race-password"),
            display_name="RACE",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = Organization(id=uuid7(), code=_uniq("O"), name="RACE", status="active")
        session.add(org)
        session.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, ctx
    finally:
        session.close()


def _aged_failed_job(session, ctx):
    """A terminal job with a genuinely FAILED, aged row. No illegal transitions."""
    cat = categories.handle_create_category(session, ctx, code="RCAT", name="R Cat")
    job = imports.handle_create_import(
        session,
        ctx,
        entity_type="product",
        file_name="race.csv",
        content=b"code,name,product_type,category_code\nRC1,RC1,goods,RCAT\n",
    )
    imports.handle_preview_import(session, ctx, job_id=job.id)
    session.execute(
        text("UPDATE mdm.product_category SET status='inactive' WHERE id=:i"),
        {"i": cat.id},
    )
    session.commit()
    imports.handle_approve_import(session, ctx, job_id=job.id)
    imports.handle_execute_import(session, ctx, job_id=job.id)
    session.execute(
        text(
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => 400) "
            "WHERE job_id = :j"
        ),
        {"j": job.id},
    )
    session.commit()
    return job.id


def _rows(session, job_id):
    return (
        session.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


def _await_lock_wait(factory, timeout: float = 30.0) -> None:
    """Block until another backend of THIS role is waiting on a lock."""
    probe = factory()
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            waiting = probe.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE usename = current_user "
                    "  AND pid <> pg_backend_pid() "
                    "  AND wait_event_type = 'Lock'"
                )
            ).scalar_one()
            probe.rollback()
            if waiting:
                return
            time.sleep(0.05)
        raise AssertionError("no backend entered a lock wait within the timeout")
    finally:
        probe.close()


def test_scenario_b_approval_first_then_purge_skips(db_engine) -> None:
    """Approval wins the lock; purge must then evaluate and SKIP."""
    factory, ctx = _seed(db_engine)
    session = factory()
    try:
        job_id = _aged_failed_job(session, ctx)
        imports.handle_approve_import(session, ctx, job_id=job_id)
        out = imports.handle_purge_import_payloads(session, ctx, older_than_days=30)
        assert out.rows_purged == 0
        session.expire_all()
        assert _rows(session, job_id)[0].payload is not None
    finally:
        session.close()


def test_scenario_c_purge_and_approval_contend(db_engine) -> None:
    """Purge contends with APPROVAL (not execution).

    Renamed: this test calls handle_approve_import. The genuine
    purge-versus-EXECUTION race lives in test_retention_execution_race.py.
    """
    factory, ctx = _seed(db_engine)
    session = factory()
    try:
        job_id = _aged_failed_job(session, ctx)
    finally:
        session.close()
    barrier = Barrier(2)
    errors: list[BaseException] = []

    def run(fn):
        def wrapper():
            s = factory()
            try:
                barrier.wait(timeout=30)
                fn(s)
            except TOLERATED:
                pass
            except BaseException as exc:
                errors.append(exc)
            finally:
                s.close()

        return wrapper

    threads = [
        Thread(
            target=run(lambda s: imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
        ),
        Thread(target=run(lambda s: imports.handle_approve_import(s, ctx, job_id=job_id))),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    assert not errors, errors

    session = factory()
    try:
        session.expire_all()
        job = session.get(ImportJob, job_id)
        assert job is not None
        rows = _rows(session, job_id)
        expired = [row for row in rows if row.error_code == "mdm.import_payload_expired"]
        if expired:
            assert all(row.payload is None for row in rows)
            assert job.status != "approved"
            with pytest.raises(ImportStateError):
                imports.handle_approve_import(session, ctx, job_id=job_id)
            session.rollback()
        else:
            assert all(row.payload is not None for row in rows)
            assert job.status == "approved"
    finally:
        session.close()


def test_scenario_e_job_becomes_ineligible_while_purge_waits(db_engine) -> None:
    """The candidate is eligible when purge selects it, then changes UNDER the
    lock. Purge must re-read and retain the payload."""
    factory, ctx = _seed(db_engine)
    holder = factory()
    started = Event()
    errors: list[BaseException] = []
    outcome: list[object] = []
    try:
        job_id = _aged_failed_job(holder, ctx)
        # Holder takes the parent row lock and does NOT commit.
        holder.execute(
            text("SELECT id FROM mdm.import_job WHERE id = :i FOR UPDATE"),
            {"i": job_id},
        )

        def purger():
            s = factory()
            try:
                started.set()
                outcome.append(imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
            except BaseException as exc:
                errors.append(exc)
            finally:
                s.close()

        thread = Thread(target=purger, daemon=True)
        thread.start()
        assert started.wait(timeout=30)
        _await_lock_wait(factory)
        # Now that the purger is genuinely blocked, make the job ineligible.
        holder.execute(
            text("UPDATE mdm.import_job SET status = 'approved' WHERE id = :i"),
            {"i": job_id},
        )
        holder.commit()
        thread.join(timeout=90)
        assert not thread.is_alive(), "purger hung"
        assert not errors, errors
        assert outcome and outcome[0].rows_purged == 0
        holder.expire_all()
        assert _rows(holder, job_id)[0].payload is not None
    finally:
        holder.rollback()
        holder.close()
