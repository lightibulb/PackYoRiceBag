# P2R-F5 regression: raw payload minimisation and explicit-window purging.
# Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text

from pyrb.modules.iam import AuthorizationDeniedError
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import categories, imports
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_IMPORT_PAYLOADS_PURGED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
UNIT_CSV = b"code,name,dimension_code,factor_to_canonical\nMAUND,Maund,mass,37.32417216\n"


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


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"r25-{uuid7()}@example.com",
            password_hash=hash_password("r25-password"),
            display_name="R25",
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
            name="R25",
            status="active",
        )
        other = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=_uniq("O"),
            name="Other",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, other.id, ctx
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


def _audit_count(session, org_id):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.org_id == org_id,
            AuditEvent.action == MDM_IMPORT_PAYLOADS_PURGED,
        )
    ).scalar_one()


def _age_rows(session, job_id, days: int) -> None:
    session.execute(
        text(
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => :d) "
            "WHERE job_id = :j"
        ),
        {"d": days, "j": job_id},
    )
    session.commit()


def test_preview_clears_blocked_and_existing_payloads(db_engine) -> None:
    factory, _org_id, _other, ctx = _seed(db_engine)
    session = factory()
    try:
        bad = b"code,name,dimension_code,factor_to_canonical\nGOOD,Good,mass,1\nBAD,Bad,weight,1\n"
        job = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="b.csv", content=bad
        )
        assert all(r.payload is not None for r in _rows(session, job.id))
        imports.handle_preview_import(session, ctx, job_id=job.id)
        session.expire_all()
        rows = _rows(session, job.id)
        blocked = [r for r in rows if r.status == "blocked"]
        assert len(blocked) == 1
        assert blocked[0].payload is None
        assert blocked[0].error_code and blocked[0].error_field
        assert blocked[0].natural_key
        pending = [r for r in rows if r.status == "pending"]
        assert len(pending) == 1 and pending[0].payload is not None
    finally:
        session.close()


def test_created_and_existing_rows_do_not_retain_payload(db_engine) -> None:
    factory, _org_id, _other, ctx = _seed(db_engine)
    session = factory()
    try:
        first = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="a.csv", content=UNIT_CSV
        )
        imports.handle_preview_import(session, ctx, job_id=first.id)
        imports.handle_approve_import(session, ctx, job_id=first.id)
        imports.handle_execute_import(session, ctx, job_id=first.id)
        session.expire_all()
        assert all(r.payload is None for r in _rows(session, first.id))

        second = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="a.csv", content=UNIT_CSV
        )
        imports.handle_preview_import(session, ctx, job_id=second.id)
        session.expire_all()
        rows = _rows(session, second.id)
        assert rows[0].status == "already_exists"
        assert rows[0].payload is None
        assert rows[0].entity_id is not None
    finally:
        session.close()


def test_failed_rows_retain_payload_until_explicit_purge(db_engine) -> None:
    """A row that previews clean but fails at execution keeps its input for retry."""
    factory, org_id, _other, ctx = _seed(db_engine)
    session = factory()
    try:
        category = categories.handle_create_category(
            session, ctx, code="CATR", name="Retention Cat"
        )
        content = b"code,name,product_type,category_code\nPROD-R,Prod R,goods,CATR\n"
        job = imports.handle_create_import(
            session, ctx, entity_type="product", file_name="p.csv", content=content
        )
        ready = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert ready.status == "preview_ready"
        # Reference becomes inactive AFTER preview: execution legitimately fails.
        session.execute(
            text("UPDATE mdm.product_category SET status = 'inactive' WHERE id = :i"),
            {"i": category.id},
        )
        session.commit()
        imports.handle_approve_import(session, ctx, job_id=job.id)
        done = imports.handle_execute_import(session, ctx, job_id=job.id)
        assert done.status == "completed_with_errors"
        session.expire_all()
        rows = _rows(session, job.id)
        assert rows[0].status == "failed"
        assert rows[0].payload is not None, "retry input must survive"

        # Recent rows are NOT purged.
        assert (
            imports.handle_purge_import_payloads(session, ctx, older_than_days=30).rows_purged == 0
        )
        assert _audit_count(session, org_id) == 0
        session.expire_all()
        assert _rows(session, job.id)[0].payload is not None

        # Age past the operator-supplied window, then purge.
        _age_rows(session, job.id, 40)
        purged = imports.handle_purge_import_payloads(session, ctx, older_than_days=30)
        assert purged.rows_purged == 1
        assert _audit_count(session, org_id) == 1
        session.expire_all()
        row = _rows(session, job.id)[0]
        assert row.payload is None
        assert row.error_code == "mdm.import_payload_expired"

        # Idempotent: a second purge changes nothing and emits no second event.
        _age_rows(session, job.id, 40)
        assert (
            imports.handle_purge_import_payloads(session, ctx, older_than_days=30).rows_purged == 0
        )
        assert _audit_count(session, org_id) == 1
    finally:
        session.close()


def test_purge_is_org_scoped_and_spares_active_jobs(db_engine) -> None:
    factory, _org_id, other_org, ctx = _seed(db_engine)
    session = factory()
    try:
        # An APPROVED (still runnable) job must never be purged.
        job = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="a.csv", content=UNIT_CSV
        )
        imports.handle_preview_import(session, ctx, job_id=job.id)
        imports.handle_approve_import(session, ctx, job_id=job.id)
        _age_rows(session, job.id, 400)
        assert (
            imports.handle_purge_import_payloads(session, ctx, older_than_days=1).rows_purged == 0
        )
        session.expire_all()
        assert _rows(session, job.id)[0].payload is not None

        # Another organization's rows are untouched by this org's purge.
        other_ctx = AuthorizationContext(user_id=ctx.user_id, org_id=other_org, permissions=ALL)
        other_job = imports.handle_create_import(
            session, other_ctx, entity_type="unit", file_name="o.csv", content=UNIT_CSV
        )
        _age_rows(session, other_job.id, 400)
        imports.handle_purge_import_payloads(session, ctx, older_than_days=1)
        session.expire_all()
        assert _rows(session, other_job.id)[0].payload is not None
    finally:
        session.close()


def test_purge_requires_authorization(db_engine) -> None:
    factory, org_id, _other, ctx = _seed(db_engine)
    session = factory()
    try:
        reader = AuthorizationContext(
            user_id=ctx.user_id,
            org_id=org_id,
            permissions=frozenset({perms.IMPORTS_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_purge_import_payloads(session, reader, older_than_days=1)
        session.rollback()
    finally:
        session.close()


def test_row_api_never_exposes_payload(db_engine) -> None:
    from pyrb.modules.mdm.application import import_queries as queries

    factory, _org, _other, ctx = _seed(db_engine)
    session = factory()
    try:
        job = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="a.csv", content=UNIT_CSV
        )
        views = queries.list_rows(session, ctx.org_id, job.id)
        assert views
        for view in views:
            assert not hasattr(view, "payload")
        assert (
            session.execute(
                select(func.count())
                .select_from(ImportJob)
                .where(ImportJob.organization_id == ctx.org_id)
            ).scalar_one()
            == 1
        )
    finally:
        session.close()
