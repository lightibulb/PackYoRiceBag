# P2R-25 regression: abandoned-job purging and the pending -> failed expiry
# transition. Real PostgreSQL.
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import func, select, text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.infrastructure.import_models import ImportRow
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
CSV = b"code,name,dimension_code,factor_to_canonical\nEXPIRE,Expire,mass,1\n"


@dataclass(frozen=True)
class Seed:
    factory: Any
    org_id: Any
    ctx: AuthorizationContext


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-16:].upper()}"


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for column in model.__table__.columns:
        if column.name in kwargs or column.nullable:
            continue
        if column.default is not None or column.server_default is not None:
            continue
        name = column.name
        if column.primary_key:
            kwargs[name] = uuid7()
        elif name.endswith("_by_id"):
            kwargs[name] = actor_id
        elif name == "status":
            kwargs[name] = "active"
        elif name == "code":
            kwargs[name] = _uniq("C")
        elif name == "name":
            kwargs[name] = "Auto"
        else:
            raise AssertionError(f"unexpected required column {model.__name__}.{name}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"ex25-{uuid7()}@example.com",
            password_hash=hash_password("ex25-password"),
            display_name="EX25",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=_uniq("O"),
            name="EX25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return Seed(factory, org.id, ctx)
    finally:
        session.close()


def _rows(session, job_id):
    return (
        session.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


def _age(session, job_id, days: int) -> None:
    session.execute(
        text(
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => :d) "
            "WHERE job_id = :j"
        ),
        {"d": days, "j": job_id},
    )
    session.commit()


def _upload(session, ctx):
    return imports.handle_create_import(
        session, ctx, entity_type="unit", file_name="e.csv", content=CSV
    )


def test_abandoned_uploaded_job_is_purged_and_row_expires(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        assert _rows(session, job.id)[0].status == "pending"
        _age(session, job.id, 400)
        purged = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert purged == 1
        session.expire_all()
        row = _rows(session, job.id)[0]
        assert row.payload is None
        assert row.status == "failed", "pending -> failed is legal per 0030"
        assert row.error_code == "mdm.import_payload_expired"
        assert row.natural_key
    finally:
        session.close()


def test_abandoned_preview_ready_job_is_purged(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        _age(session, job.id, 400)
        assert imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30) == 1
        session.expire_all()
        assert _rows(session, job.id)[0].payload is None
    finally:
        session.close()


def test_processing_job_is_never_purged(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        # approved -> processing is a legal job transition.
        session.execute(
            text("UPDATE mdm.import_job SET status = 'processing' WHERE id = :i"),
            {"i": job.id},
        )
        session.commit()
        _age(session, job.id, 400)
        assert imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=1) == 0
        session.expire_all()
        assert _rows(session, job.id)[0].payload is not None
    finally:
        session.close()


def test_terminal_row_status_is_never_changed_by_purge(db_engine) -> None:
    """0030 forbids transitions out of terminal states; purge clears payload only."""
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        imports.handle_execute_import(session, seed.ctx, job_id=job.id)
        session.expire_all()
        row = _rows(session, job.id)[0]
        assert row.status == "created"
        # Re-introduce a payload directly to prove purge does not transition it.
        session.execute(
            text(
                "UPDATE mdm.import_row "
                'SET payload = \'{"headers":[],"cells":[]}\'::jsonb, '
                "    updated_at = now() - make_interval(days => 400) "
                "WHERE id = :i"
            ),
            {"i": row.id},
        )
        session.commit()
        assert imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30) == 1
        session.expire_all()
        after = _rows(session, job.id)[0]
        assert after.payload is None
        assert after.status == "created"
        assert after.entity_id is not None
    finally:
        session.close()


def test_expiry_purge_is_idempotent_and_org_scoped(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        _age(session, job.id, 400)
        assert imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30) == 1
        assert imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30) == 0
        other = _insert(
            session,
            Organization,
            seed.ctx.user_id,
            id=uuid7(),
            code=_uniq("O"),
            name="Other",
            status="active",
        )
        other_ctx = AuthorizationContext(user_id=seed.ctx.user_id, org_id=other.id, permissions=ALL)
        other_job = _upload(session, other_ctx)
        _age(session, other_job.id, 400)
        imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        session.expire_all()
        assert _rows(session, other_job.id)[0].payload is not None
        assert (
            session.execute(
                select(func.count())
                .select_from(ImportRow)
                .where(ImportRow.organization_id == other.id, ImportRow.payload.is_not(None))
            ).scalar_one()
            == 1
        )
    finally:
        session.close()
