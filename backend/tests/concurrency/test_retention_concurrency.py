"""P2RES §5: purge must serialize with the import lifecycle."""

from __future__ import annotations

import time
from threading import Barrier, Thread

import pytest
from sqlalchemy import select, text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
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
TOLERATED = (ImportStateError,)
CSV = b"code,name,dimension_code,factor_to_canonical\nRC,RC,mass,1\n"


def _uniq(p):
    return f"{p}{uuid7().hex[-16:].upper()}"


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for c in model.__table__.columns:
        if c.name in kwargs or c.nullable:
            continue
        if c.default is not None or c.server_default is not None:
            continue
        n = c.name
        if c.primary_key:
            kwargs[n] = uuid7()
        elif n.endswith("_by_id"):
            kwargs[n] = actor_id
        elif n == "status":
            kwargs[n] = "active"
        elif n == "code":
            kwargs[n] = _uniq("C")
        elif n == "name":
            kwargs[n] = "Auto"
        else:
            raise AssertionError(n)
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        a = User(
            id=uuid7(),
            login_identity=f"rc-{uuid7()}@example.com",
            password_hash=hash_password("rc-password"),
            display_name="RC",
            is_active=True,
        )
        s.add(a)
        s.commit()
        org = _insert(
            s, Organization, a.id, id=uuid7(), code=_uniq("O"), name="RC", status="active"
        )
        return factory, AuthorizationContext(user_id=a.id, org_id=org.id, permissions=ALL)
    finally:
        s.close()


def _run(workers):
    errors: list[BaseException] = []

    def wrap(fn):
        def runner():
            try:
                fn()
            except TOLERATED:
                pass
            except BaseException as exc:
                errors.append(exc)

        return runner

    threads = [Thread(target=wrap(w)) for w in workers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    return errors


def _prepared(factory, ctx, terminal=True):
    """A terminal job with a genuinely FAILED row, or an approved job.

    The failed row is produced by deactivating its reference AFTER preview.
    Forcing created -> failed by raw SQL is rejected by the 0030 trigger.
    """
    s = factory()
    try:
        if terminal:
            job_id = _failed_row_job(s, ctx)
            _age(s, job_id)
            return job_id
        job = imports.handle_create_import(
            s, ctx, entity_type="unit", file_name="rc.csv", content=CSV
        )
        imports.handle_preview_import(s, ctx, job_id=job.id)
        imports.handle_approve_import(s, ctx, job_id=job.id)
        return job.id
    finally:
        s.close()


def _failed_row_job(s, ctx):
    """Produce a FAILED row legitimately: the reference goes inactive AFTER
    preview, so execution fails that row. Forcing created->failed by SQL would
    be rejected by the 0030 transition trigger."""
    from pyrb.modules.mdm.application.commands import categories

    cat = categories.handle_create_category(s, ctx, code="RTCAT", name="RT Cat")
    job = imports.handle_create_import(
        s,
        ctx,
        entity_type="product",
        file_name="rt.csv",
        content=b"code,name,product_type,category_code\nRTP,RTP,goods,RTCAT\n",
    )
    imports.handle_preview_import(s, ctx, job_id=job.id)
    s.execute(text("UPDATE mdm.product_category SET status='inactive' WHERE id=:i"), {"i": cat.id})
    s.commit()
    imports.handle_approve_import(s, ctx, job_id=job.id)
    imports.handle_execute_import(s, ctx, job_id=job.id)
    return job.id


def _age(s, job_id, days=400):
    s.execute(
        text(
            "UPDATE mdm.import_job SET updated_at = now() - make_interval(days => :d) WHERE id = :j"
        ),
        {"d": days, "j": job_id},
    )
    s.execute(
        text(
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => :d) "
            "WHERE job_id = :j"
        ),
        {"d": days, "j": job_id},
    )
    s.commit()


def _preview_ready_job(factory, ctx, *, days: int = 400):
    s = factory()
    try:
        job = imports.handle_create_import(
            s, ctx, entity_type="unit", file_name="rc.csv", content=CSV
        )
        imports.handle_preview_import(s, ctx, job_id=job.id)
        _age(s, job.id, days)
        return job.id
    finally:
        s.close()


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


def test_two_simultaneous_purges_are_serialized(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _prepared(factory, ctx)
    barrier = Barrier(2)

    outcomes = []

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            outcomes.append(imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
        finally:
            s.close()

    assert not _run([worker, worker])
    assert len(outcomes) == 2
    assert sorted(item.rows_purged for item in outcomes) == [0, 1]
    assert sum(item.jobs_affected for item in outcomes) == 1
    s = factory()
    try:
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        assert rows and all(r.payload is None for r in rows)
        audit_count = s.execute(
            text(
                "SELECT count(*) FROM audit.event "
                "WHERE organization_id = :o AND action = 'mdm.import.payloads_purged'"
            ),
            {"o": ctx.org_id},
        ).scalar_one()
        assert audit_count == 1
    finally:
        s.close()


def test_purge_racing_approval_never_yields_executable_expired_job(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _prepared(factory, ctx)
    barrier = Barrier(2)

    purge_outcomes = []

    def purge():
        s = factory()
        try:
            barrier.wait(timeout=30)
            purge_outcomes.append(imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
        finally:
            s.close()

    def approve():
        s = factory()
        try:
            barrier.wait(timeout=30)
            imports.handle_approve_import(s, ctx, job_id=job_id)
        finally:
            s.close()

    assert not _run([purge, approve])
    assert len(purge_outcomes) == 1
    s = factory()
    try:
        session_job = s.get(ImportJob, job_id)
        assert session_job is not None
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        expired = any(r.error_code == "mdm.import_payload_expired" for r in rows)
        if expired:
            assert all(r.payload is None for r in rows)
            assert session_job.status != "approved"
            assert purge_outcomes[0].rows_purged == 1
            with pytest.raises(ImportStateError):
                imports.handle_approve_import(s, ctx, job_id=job_id)
            s.rollback()
        else:
            assert all(r.payload is not None for r in rows)
            assert session_job.status == "approved"
            assert purge_outcomes[0].rows_purged == 0
    finally:
        s.close()


def test_purge_skips_job_that_became_processing(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _prepared(factory, ctx, terminal=False)
    s = factory()
    try:
        s.execute(text("UPDATE mdm.import_job SET status='processing' WHERE id=:i"), {"i": job_id})
        s.execute(
            text(
                "UPDATE mdm.import_job SET updated_at = now() - make_interval(days=>400) "
                "WHERE id=:j"
            ),
            {"j": job_id},
        )
        s.execute(
            text(
                "UPDATE mdm.import_row SET updated_at = now() - make_interval(days=>400) "
                "WHERE job_id=:j"
            ),
            {"j": job_id},
        )
        s.commit()
        out = imports.handle_purge_import_payloads(s, ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 0
        s.expire_all()
        job = s.get(ImportJob, job_id)
        assert job is not None and job.status == "processing"
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        assert all(r.payload is not None for r in rows)
    finally:
        s.close()


def test_approval_holding_lock_prevents_abandonment_expiration(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _preview_ready_job(factory, ctx)
    holder = factory()
    outcome = []
    errors: list[BaseException] = []
    try:
        holder.execute(
            text("SELECT id FROM mdm.import_job WHERE id = :i FOR UPDATE"),
            {"i": job_id},
        )

        def purger() -> None:
            s = factory()
            try:
                outcome.append(imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
            except BaseException as exc:
                errors.append(exc)
            finally:
                s.close()

        thread = Thread(target=purger, daemon=True)
        thread.start()
        _await_lock_wait(factory)
        holder.execute(
            text(
                "UPDATE mdm.import_job SET status = 'approved', approved_at = now(), "
                "approved_by_id = :u WHERE id = :i"
            ),
            {"u": ctx.user_id, "i": job_id},
        )
        holder.commit()
        thread.join(timeout=90)
        assert not thread.is_alive(), "purger hung"
        assert not errors, errors
        assert outcome and outcome[0].abandoned_jobs_expired == 0
        assert outcome[0].abandoned_jobs_skipped == 1
        holder.expire_all()
        job = holder.get(ImportJob, job_id)
        assert job is not None and job.status == "approved"
        rows = holder.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        assert rows and all(r.payload is not None for r in rows)
    finally:
        holder.rollback()
        holder.close()


def test_race_expiration_and_approval_barrier(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _preview_ready_job(factory, ctx)
    barrier = Barrier(2)
    errors: list[BaseException] = []
    outcome: list[object] = []

    def expire() -> None:
        s = factory()
        try:
            barrier.wait(timeout=30)
            outcome.append(imports.handle_purge_import_payloads(s, ctx, older_than_days=30))
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    def approve() -> None:
        s = factory()
        try:
            barrier.wait(timeout=30)
            imports.handle_approve_import(s, ctx, job_id=job_id)
        except TOLERATED:
            pass
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    threads = [Thread(target=expire), Thread(target=approve)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    assert not errors, errors
    assert outcome

    s = factory()
    try:
        s.expire_all()
        job = s.get(ImportJob, job_id)
        assert job is not None
        assert job.status in {"expired", "approved"}
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        if job.status == "expired":
            assert rows and all(r.payload is None for r in rows)
            with pytest.raises(ImportStateError):
                imports.handle_approve_import(s, ctx, job_id=job_id)
            s.rollback()
        else:
            assert rows and all(r.payload is not None for r in rows)
    finally:
        s.close()
