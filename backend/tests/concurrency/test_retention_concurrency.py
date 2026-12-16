"""P2RES §5: purge must serialize with the import lifecycle."""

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
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportRow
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
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => :d) "
            "WHERE job_id = :j"
        ),
        {"d": days, "j": job_id},
    )
    s.commit()


def test_two_simultaneous_purges_are_serialized(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _prepared(factory, ctx)
    barrier = Barrier(2)

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            imports.handle_purge_import_payloads(s, ctx, older_than_days=30)
        finally:
            s.close()

    assert not _run([worker, worker])
    s = factory()
    try:
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        assert all(r.payload is None for r in rows)
    finally:
        s.close()


def test_purge_racing_approval_never_yields_executable_expired_job(db_engine) -> None:
    factory, ctx = _seed(db_engine)
    job_id = _prepared(factory, ctx)
    barrier = Barrier(2)

    def purge():
        s = factory()
        try:
            barrier.wait(timeout=30)
            imports.handle_purge_import_payloads(s, ctx, older_than_days=30)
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
    s = factory()
    try:
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        expired = any(r.error_code == "mdm.import_payload_expired" for r in rows)
        if expired:
            with pytest.raises(ImportStateError):
                imports.handle_approve_import(s, ctx, job_id=job_id)
            s.rollback()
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
                "UPDATE mdm.import_row SET updated_at = now() - make_interval(days=>400) "
                "WHERE job_id=:j"
            ),
            {"j": job_id},
        )
        s.commit()
        out = imports.handle_purge_import_payloads(s, ctx, older_than_days=30)
        assert out.rows_purged == 0
        s.expire_all()
        rows = s.execute(select(ImportRow).where(ImportRow.job_id == job_id)).scalars().all()
        assert all(r.payload is not None for r in rows)
    finally:
        s.close()
