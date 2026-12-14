# P2.5 import lifecycle. Real PostgreSQL.
#
# P25-32: the context must hold the TARGET ENTITY's create capability as well as
# the import capabilities. Executing a unit import delegates to
# units.handle_create_unit, which re-checks mdm:units.manage (AC-02). Without it
# every row failed with iam.forbidden and the job ended completed_with_errors.
# The authorization behaviour is correct; the fixture was under-privileged.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import categories, imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_IMPORT_CREATED,
    MDM_IMPORT_FINISHED,
    MDM_IMPORT_PREVIEWED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
UNIT_CSV = (
    b"code,name,dimension_code,factor_to_canonical\n"
    b"MAUND,Maund (org),mass,37.32417216\n"
    b"SEER,Seer (org),mass,0.933104304\n"
)


def _uniq(prefix: str) -> str:
    """Random TAIL of UUIDv7, never the timestamp prefix (P24-13)."""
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
            login_identity=f"i25-{uuid7()}@example.com",
            password_hash=hash_password("i25-password"),
            display_name="I25",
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
            name="I25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, ctx
    finally:
        session.close()


def _count(session, org_id, action):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def _upload(session, ctx, entity_type="unit", content=UNIT_CSV):
    return imports.handle_create_import(
        session, ctx, entity_type=entity_type, file_name="units.csv", content=content
    )


def test_preview_does_not_create_master_data_then_execute_creates(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        job = _upload(session, ctx)
        assert job.status == "uploaded"
        assert job.row_count == 2
        assert _count(session, org_id, MDM_IMPORT_CREATED) == 1
        previewed = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert previewed.status == "preview_ready"
        assert previewed.blocked_count == 0
        assert previewed.exists_count == 0
        assert (
            session.execute(
                select(func.count())
                .select_from(UnitOfMeasure)
                .where(UnitOfMeasure.organization_id == org_id)
            ).scalar_one()
            == 0
        )
        assert _count(session, org_id, MDM_IMPORT_PREVIEWED) == 1
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, ctx, job_id=job.id)
        session.rollback()
        imports.handle_approve_import(session, ctx, job_id=job.id)
        done = imports.handle_execute_import(session, ctx, job_id=job.id)
        assert done.status == "completed", done.failed_count
        assert done.created_count == 2
        assert done.failed_count == 0
        assert _count(session, org_id, MDM_IMPORT_FINISHED) == 1
        rows = (
            session.execute(
                select(ImportRow).where(ImportRow.job_id == job.id).order_by(ImportRow.row_number)
            )
            .scalars()
            .all()
        )
        assert [row.status for row in rows] == ["created", "created"]
        assert all(row.entity_id is not None for row in rows)
        assert all(row.payload is None for row in rows)
    finally:
        session.close()


def test_reexecution_is_idempotent(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        first = _upload(session, ctx)
        imports.handle_preview_import(session, ctx, job_id=first.id)
        imports.handle_approve_import(session, ctx, job_id=first.id)
        imports.handle_execute_import(session, ctx, job_id=first.id)
        second = _upload(session, ctx)
        previewed = imports.handle_preview_import(session, ctx, job_id=second.id)
        assert previewed.exists_count == 2
        imports.handle_approve_import(session, ctx, job_id=second.id)
        done = imports.handle_execute_import(session, ctx, job_id=second.id)
        assert done.status == "completed"
        assert done.created_count == 0
        assert done.exists_count == 2
        assert (
            session.execute(
                select(func.count())
                .select_from(UnitOfMeasure)
                .where(UnitOfMeasure.organization_id == org_id)
            ).scalar_one()
            == 2
        )
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, ctx, job_id=second.id)
        session.rollback()
    finally:
        session.close()


def test_blocked_rows_cannot_be_approved_or_executed(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        bad = b"code,name,dimension_code,factor_to_canonical\nGOOD,Good,mass,1\nBAD,Bad,weight,1\n"
        job = _upload(session, ctx, content=bad)
        previewed = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert previewed.status == "validation_failed"
        assert previewed.blocked_count == 1
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(session, ctx, job_id=job.id)
        session.rollback()
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, ctx, job_id=job.id)
        session.rollback()
        blocked = (
            session.execute(
                select(ImportRow).where(ImportRow.job_id == job.id, ImportRow.status == "blocked")
            )
            .scalars()
            .all()
        )
        assert len(blocked) == 1
        assert blocked[0].error_field == "dimension_code"
        assert blocked[0].error_detail
    finally:
        session.close()


def test_unresolved_reference_blocks_and_parents_first_works(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        forward = b"code,name,parent_code\nCHILD,Child,PARENT\nPARENT,Parent,\n"
        job = _upload(session, ctx, entity_type="product_category", content=forward)
        previewed = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert previewed.status == "validation_failed"
        assert previewed.blocked_count == 1
        ordered = b"code,name,parent_code\nPARENT,Parent,\nCHILD,Child,PARENT\n"
        good = _upload(session, ctx, entity_type="product_category", content=ordered)
        ready = imports.handle_preview_import(session, ctx, job_id=good.id)
        assert ready.status == "preview_ready"
        imports.handle_approve_import(session, ctx, job_id=good.id)
        done = imports.handle_execute_import(session, ctx, job_id=good.id)
        assert done.status == "completed"
        assert done.created_count == 2
    finally:
        session.close()


def test_definition_immutable_and_transition_trigger(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        job = _upload(session, ctx)
        for stmt, params in (
            (
                "UPDATE mdm.import_job SET entity_type = 'party' WHERE id = :i",
                {"i": job.id},
            ),
            (
                "UPDATE mdm.import_job SET file_sha256 = :s WHERE id = :i",
                {"s": "0" * 64, "i": job.id},
            ),
            (
                "UPDATE mdm.import_job SET status = 'completed' WHERE id = :i",
                {"i": job.id},
            ),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                session.execute(text(stmt), params)
                session.flush()
            session.rollback()
            assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        session.expire_all()
        assert session.get(ImportJob, job.id).status == "uploaded"
    finally:
        session.close()


def test_audit_failure_rolls_back_upload(db_engine, monkeypatch) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            _upload(session, ctx)
        session.rollback()
        monkeypatch.undo()
        assert (
            session.execute(
                select(func.count())
                .select_from(ImportJob)
                .where(ImportJob.organization_id == org_id)
            ).scalar_one()
            == 0
        )
        assert (
            session.execute(
                select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
            ).scalar_one()
            == 0
        )
    finally:
        session.close()


def test_multi_column_payload_field_alignment(db_engine) -> None:
    """P25-16 regression: PostgreSQL JSONB does NOT preserve object key order.

    The product template order differs from JSONB's length-then-bytes ordering,
    so a {header: value} object payload would misassign fields. Ordered
    header/cell arrays must keep every value in its own column.
    """
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        category = categories.handle_create_category(session, ctx, code="CAT1", name="Category One")
        content = (
            b"code,name,product_type,description,category_code,brand_name,"
            b"barcode,external_ref\n"
            b"RICE-1,Super Rice,goods,Long grain,CAT1,BrandX,123456,EXT-1\n"
        )
        job = _upload(session, ctx, entity_type="product", content=content)
        previewed = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert previewed.status == "preview_ready", previewed.blocked_count
        imports.handle_approve_import(session, ctx, job_id=job.id)
        done = imports.handle_execute_import(session, ctx, job_id=job.id)
        assert done.status == "completed"
        assert done.created_count == 1
        product = session.execute(
            select(Product).where(Product.organization_id == org_id)
        ).scalar_one()
        assert product.code == "RICE-1"
        assert product.name == "Super Rice"
        assert product.product_type == "goods"
        assert product.description == "Long grain"
        assert product.category_id == category.id
        assert product.brand_name == "BrandX"
        assert product.barcode == "123456"
        assert product.external_ref == "EXT-1"
    finally:
        session.close()
