"""P2RES §3/§5/§7: retention must never make a usable job unusable."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import select, text

from pyrb.modules.iam import AuthorizationDeniedError
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.mdm.infrastructure.import_repositories import PAYLOAD_EXPIRED_CODE
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
CSV = b"code,name,dimension_code,factor_to_canonical\nRL,RL,mass,1\n"


@dataclass(frozen=True)
class Seed:
    factory: Any
    org_id: Any
    ctx: AuthorizationContext


def _uniq(p: str) -> str:
    return f"{p}{uuid7().hex[-16:].upper()}"


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for column in model.__table__.columns:
        if column.name in kwargs or column.nullable:
            continue
        if column.default is not None or column.server_default is not None:
            continue
        n = column.name
        if column.primary_key:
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
            raise AssertionError(f"unexpected column {model.__name__}.{n}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"rl-{uuid7()}@example.com",
            password_hash=hash_password("rl-password"),
            display_name="RL",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        org = _insert(
            s, Organization, actor.id, id=uuid7(), code=_uniq("O"), name="RL", status="active"
        )
        return Seed(
            factory, org.id, AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        )
    finally:
        s.close()


def _rows(s, job_id):
    return (
        s.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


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


def _upload(s, ctx):
    return imports.handle_create_import(s, ctx, entity_type="unit", file_name="rl.csv", content=CSV)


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


def test_recent_uploaded_job_stays_usable_inside_abandonment_window(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job = _upload(s, seed.ctx)
        _age(s, job.id, days=89)
        out = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 0
        s.expire_all()
        assert s.get(ImportJob, job.id).status == "uploaded"
        assert _rows(s, job.id)[0].payload is not None
        ready = imports.handle_preview_import(s, seed.ctx, job_id=job.id)
        assert ready.status == "preview_ready"
    finally:
        s.close()


def test_abandoned_uploaded_job_expires_and_stays_terminal(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job = _upload(s, seed.ctx)
        _age(s, job.id, days=91)
        out = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 1
        assert out.abandoned_rows_cleared == 1
        s.expire_all()
        assert s.get(ImportJob, job.id).status == "expired"
        row = _rows(s, job.id)[0]
        assert row.payload is None
        assert row.status == "failed"
        assert row.error_code == PAYLOAD_EXPIRED_CODE
        with pytest.raises(ImportStateError):
            imports.handle_preview_import(s, seed.ctx, job_id=job.id)
        s.rollback()
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(s, seed.ctx, job_id=job.id)
        s.rollback()
    finally:
        s.close()


def test_abandoned_preview_ready_job_expires_and_cannot_execute(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job = _upload(s, seed.ctx)
        imports.handle_preview_import(s, seed.ctx, job_id=job.id)
        _age(s, job.id, days=91)
        out = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 1
        s.expire_all()
        assert s.get(ImportJob, job.id).status == "expired"
        assert _rows(s, job.id)[0].payload is None
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(s, seed.ctx, job_id=job.id)
        s.rollback()
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(s, seed.ctx, job_id=job.id)
        s.rollback()
    finally:
        s.close()


def test_terminal_job_is_purged_and_cannot_become_executable(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job_id = _failed_row_job(s, seed.ctx)
        _age(s, job_id)
        out = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert out.rows_purged == 1 and out.jobs_affected == 1
        s.expire_all()
        assert _rows(s, job_id)[0].payload is None
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(s, seed.ctx, job_id=job_id)
        s.rollback()
    finally:
        s.close()


def test_purge_is_idempotent_and_reports_counters(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job_id = _failed_row_job(s, seed.ctx)
        _age(s, job_id)
        first = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert first.jobs_examined == 1 and first.rows_purged == 1
        second = imports.handle_purge_import_payloads(s, seed.ctx, older_than_days=30)
        assert second.rows_purged == 0 and second.jobs_affected == 0
    finally:
        s.close()


def test_retention_requires_dedicated_permission(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        executor = AuthorizationContext(
            seed.ctx.user_id,
            seed.org_id,
            frozenset({perms.IMPORTS_EXECUTE, perms.IMPORTS_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_purge_import_payloads(s, executor, older_than_days=1)
        s.rollback()
        manager = AuthorizationContext(
            seed.ctx.user_id,
            seed.org_id,
            frozenset({perms.IMPORTS_RETENTION_MANAGE}),
        )
        imports.handle_purge_import_payloads(s, manager, older_than_days=1)
    finally:
        s.close()


def test_execution_permission_still_works(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job = _upload(s, seed.ctx)
        imports.handle_preview_import(s, seed.ctx, job_id=job.id)
        imports.handle_approve_import(s, seed.ctx, job_id=job.id)
        done = imports.handle_execute_import(s, seed.ctx, job_id=job.id)
        assert done.status == "completed"
    finally:
        s.close()
