"""F03: purge versus EXECUTION — the genuinely reachable overlap.

`failed` and `completed_with_errors` appear in BOTH PURGEABLE_JOB_STATUSES and
EXECUTABLE_FROM, so a retryable job is simultaneously purge-eligible and
executable. That is the real race; approval is a different scenario.

Three tests, named for what they actually do:
  * two SEQUENTIAL ordering tests (deterministic, not races), and
  * one genuine barrier-started race with interleaving-independent invariants.

Nothing here reproduces the locking algorithm; every call goes through the real
application handlers on independent PostgreSQL sessions.
"""

from __future__ import annotations

from threading import Barrier, Thread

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
EXPIRED = "mdm.import_payload_expired"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-16:].upper()}"


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"exrace-{uuid7()}@example.com",
            password_hash=hash_password("exrace-password"),
            display_name="EXRACE",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = Organization(id=uuid7(), code=_uniq("O"), name="EXRACE", status="active")
        session.add(org)
        session.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, ctx
    finally:
        session.close()


def _retryable_job(session, ctx):
    """A completed_with_errors job with one FAILED row that still has payload.

    The reference goes inactive AFTER preview, so execution legitimately fails
    the row. Forcing created->failed by SQL is rejected by the 0030 trigger.
    The job status is in BOTH purge-eligible and executable sets.
    """
    cat = categories.handle_create_category(session, ctx, code="EXC", name="EX Cat")
    job = imports.handle_create_import(
        session,
        ctx,
        entity_type="product",
        file_name="exrace.csv",
        content=b"code,name,product_type,category_code\nEXR,EXR,goods,EXC\n",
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
    return job.id, cat.id


def _rows(session, job_id):
    return (
        session.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


def _assert_consistent(session, ctx, job_id) -> None:
    """Invariants that must hold under EVERY interleaving."""
    session.expire_all()
    job = session.get(ImportJob, job_id)
    assert job is not None
    rows = _rows(session, job_id)
    for row in rows:
        if row.error_code == EXPIRED:
            assert row.payload is None, "expired row must not retain payload"
        if row.status == "created":
            assert row.entity_id is not None
            assert row.error_code != EXPIRED, "created row cannot be expired"
    if any(r.error_code == EXPIRED for r in rows):
        # The core invariant: never executable after irreversible removal.
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, ctx, job_id=job_id)
        session.rollback()


def test_ordering_purge_first_then_execution_is_refused(db_engine) -> None:
    """SEQUENTIAL, not a race. Purge wins; execution must then be refused."""
    factory, ctx = _seed(db_engine)
    session = factory()
    try:
        job_id, _cat = _retryable_job(session, ctx)
        out = imports.handle_purge_import_payloads(session, ctx, older_than_days=30)
        assert out.rows_purged == 1
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, ctx, job_id=job_id)
        session.rollback()
        _assert_consistent(session, ctx, job_id)
    finally:
        session.close()


def test_ordering_execution_first_then_purge_spares_created_rows(db_engine) -> None:
    """SEQUENTIAL, not a race. Execution legitimately consumes the payload."""
    factory, ctx = _seed(db_engine)
    session = factory()
    try:
        job_id, cat_id = _retryable_job(session, ctx)
        # Make the retry succeed so the row becomes created.
        session.execute(
            text("UPDATE mdm.product_category SET status='active' WHERE id=:i"),
            {"i": cat_id},
        )
        session.commit()
        imports.handle_approve_import(session, ctx, job_id=job_id)
        done = imports.handle_execute_import(session, ctx, job_id=job_id)
        assert done.created_count == 1
        session.expire_all()
        row = _rows(session, job_id)[0]
        assert row.status == "created" and row.entity_id is not None
        out = imports.handle_purge_import_payloads(session, ctx, older_than_days=30)
        assert out.rows_purged == 0, "a created row is terminal, not retryable"
        _assert_consistent(session, ctx, job_id)
    finally:
        session.close()


def test_race_purge_and_execution_barrier(db_engine) -> None:
    """GENUINE RACE: both handlers start together on independent sessions."""
    factory, ctx = _seed(db_engine)
    session = factory()
    try:
        job_id, _cat = _retryable_job(session, ctx)
    finally:
        session.close()

    barrier = Barrier(2)
    errors: list[BaseException] = []

    def worker(fn):
        def run():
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

        return run

    threads = [
        Thread(
            target=worker(
                lambda s: imports.handle_purge_import_payloads(s, ctx, older_than_days=30)
            )
        ),
        Thread(target=worker(lambda s: imports.handle_execute_import(s, ctx, job_id=job_id))),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    assert not errors, errors

    session = factory()
    try:
        _assert_consistent(session, ctx, job_id)
        job = session.get(ImportJob, job_id)
        assert job is not None
        rows = _rows(session, job_id)
        assert len(rows) == 1
        row = rows[0]
        if row.error_code == EXPIRED:
            assert row.payload is None
        else:
            assert row.payload is not None
            assert job.status in ("completed_with_errors", "completed", "approved")
    finally:
        session.close()
