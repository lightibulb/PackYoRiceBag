"""D10 regression: abandoned import expiration and Phase 2 retention lifecycle.

Owner-approved D10 policy (90-day abandonment window) is implemented here:
uploaded/preview_ready jobs idle past 90 days move to the terminal `expired`
state, their payload bytes are removed, and job/row/audit history is preserved.
Younger pre-approval jobs stay usable; approved/processing jobs are never
expired. The D1 explicit-window purge of retryable rows in terminal jobs is
unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import func, select, text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import import_queries as queries
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import categories, imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.mdm.infrastructure.import_repositories import PAYLOAD_EXPIRED_CODE
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_IMPORT_CREATED, MDM_IMPORT_EXPIRED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder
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


def _age(session, job_id, days: int = 400) -> None:
    session.execute(
        text(
            "UPDATE mdm.import_job SET updated_at = now() - make_interval(days => :d) WHERE id = :j"
        ),
        {"d": days, "j": job_id},
    )
    session.execute(
        text(
            "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => :d) "
            "WHERE job_id = :j"
        ),
        {"d": days, "j": job_id},
    )
    session.commit()


def _audit_count(session, org_id, action: str) -> int:
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def _upload(session, ctx):
    return imports.handle_create_import(
        session, ctx, entity_type="unit", file_name="e.csv", content=CSV
    )


def _failed_row_job(session, ctx):
    """A genuinely FAILED row: the reference goes inactive AFTER preview.

    Forcing created -> failed by SQL would be rejected by the 0030 trigger.
    """
    cat = categories.handle_create_category(session, ctx, code="EXCAT", name="EX Cat")
    job = imports.handle_create_import(
        session,
        ctx,
        entity_type="product",
        file_name="ex.csv",
        content=b"code,name,product_type,category_code\nEXP,EXP,goods,EXCAT\n",
    )
    imports.handle_preview_import(session, ctx, job_id=job.id)
    session.execute(
        text("UPDATE mdm.product_category SET status='inactive' WHERE id=:i"),
        {"i": cat.id},
    )
    session.commit()
    imports.handle_approve_import(session, ctx, job_id=job.id)
    imports.handle_execute_import(session, ctx, job_id=job.id)
    return job.id


def test_recent_pre_approval_jobs_remain_usable(db_engine) -> None:
    """Within the 90-day D10 window uploaded/preview_ready stay usable."""
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        uploaded = _upload(session, seed.ctx)
        _age(session, uploaded.id, days=89)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 0
        session.expire_all()
        assert session.get(ImportJob, uploaded.id).status == "uploaded"
        assert _rows(session, uploaded.id)[0].payload is not None
        ready = imports.handle_preview_import(session, seed.ctx, job_id=uploaded.id)
        assert ready.status == "preview_ready"

        preview_ready = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=preview_ready.id)
        _age(session, preview_ready.id, days=89)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.abandoned_jobs_expired == 0
        session.expire_all()
        assert session.get(ImportJob, preview_ready.id).status == "preview_ready"
        assert _rows(session, preview_ready.id)[0].payload is not None
    finally:
        session.close()


def test_abandoned_uploaded_job_expires_and_cannot_be_previewed(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        _age(session, job.id, days=91)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 1
        assert out.abandoned_rows_cleared == 1
        assert _audit_count(session, seed.org_id, MDM_IMPORT_EXPIRED) == 1
        session.expire_all()
        persisted = session.get(ImportJob, job.id)
        assert persisted is not None and persisted.status == "expired"
        row = _rows(session, job.id)[0]
        assert row.payload is None
        assert row.status == "failed"
        assert row.error_code == PAYLOAD_EXPIRED_CODE
        with pytest.raises(ImportStateError):
            imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        session.rollback()
    finally:
        session.close()


def test_abandoned_preview_ready_job_expires_and_cannot_be_approved_or_executed(
    db_engine,
) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        _age(session, job.id, days=91)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 1
        assert _audit_count(session, seed.org_id, MDM_IMPORT_EXPIRED) == 1
        session.expire_all()
        persisted = session.get(ImportJob, job.id)
        assert persisted is not None and persisted.status == "expired"
        assert _rows(session, job.id)[0].payload is None
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        session.rollback()
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, seed.ctx, job_id=job.id)
        session.rollback()
    finally:
        session.close()


def test_eligibility_uses_job_last_activity_not_row_age(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        # The row is old, but the job was touched recently: not abandoned.
        session.execute(
            text(
                "UPDATE mdm.import_row SET updated_at = now() - make_interval(days => 400) "
                "WHERE job_id = :j"
            ),
            {"j": job.id},
        )
        session.commit()
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.abandoned_jobs_expired == 0
        session.expire_all()
        assert session.get(ImportJob, job.id).status == "uploaded"
        assert _rows(session, job.id)[0].payload is not None

        _age(session, job.id, days=91)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.abandoned_jobs_expired == 1
        session.expire_all()
        assert session.get(ImportJob, job.id).status == "expired"
    finally:
        session.close()


def test_processing_job_is_never_purged_or_expired(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        session.execute(
            text("UPDATE mdm.import_job SET status = 'processing' WHERE id = :i"),
            {"i": job.id},
        )
        session.commit()
        _age(session, job.id)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=1)
        assert out.rows_purged == 0
        assert out.abandoned_jobs_expired == 0
        session.expire_all()
        assert session.get(ImportJob, job.id).status == "processing"
        assert _rows(session, job.id)[0].payload is not None
    finally:
        session.close()


def test_terminal_row_status_is_never_changed_by_purge(db_engine) -> None:
    """0030/0031 forbid transitions out of terminal states; payload only."""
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
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.rows_purged == 1
        session.expire_all()
        after = _rows(session, job.id)[0]
        assert after.payload is None
        assert after.status == "created"
        assert after.entity_id is not None
    finally:
        session.close()


def test_expiry_is_idempotent_and_org_scoped(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job_id = _failed_row_job(session, seed.ctx)
        _age(session, job_id)
        first = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert first.rows_purged == 1
        second = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert second.rows_purged == 0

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
        _age(session, other_job.id)
        imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        session.expire_all()
        assert _rows(session, other_job.id)[0].payload is not None
        assert session.get(ImportJob, other_job.id).status == "uploaded"
    finally:
        session.close()


def test_expiration_preserves_job_rows_and_audit_history(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        before = session.get(ImportJob, job.id)
        assert before is not None
        original = {
            "file_name": before.file_name,
            "file_sha256": before.file_sha256,
            "byte_size": before.byte_size,
            "row_count": before.row_count,
            "created_by_id": before.created_by_id,
        }
        row_before = _rows(session, job.id)[0]
        row_id = row_before.id
        natural_key = row_before.natural_key
        assert _audit_count(session, seed.org_id, MDM_IMPORT_CREATED) == 1

        _age(session, job.id, days=91)
        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert out.abandoned_jobs_expired == 1
        assert out.abandoned_rows_cleared == 1
        assert _audit_count(session, seed.org_id, MDM_IMPORT_CREATED) == 1
        assert _audit_count(session, seed.org_id, MDM_IMPORT_EXPIRED) == 1

        session.expire_all()
        after = session.get(ImportJob, job.id)
        assert after is not None
        assert after.status == "expired"
        for field, value in original.items():
            assert getattr(after, field) == value
        visible = queries.list_jobs(session, seed.org_id, status="expired")
        assert job.id in {view.id for view in visible}
        rows = _rows(session, job.id)
        assert len(rows) == 1
        assert rows[0].id == row_id
        assert rows[0].natural_key == natural_key
        assert rows[0].payload is None
        assert rows[0].status == "failed"
        assert rows[0].error_code == PAYLOAD_EXPIRED_CODE

        events = session.scalars(
            select(AuditEvent).where(
                AuditEvent.org_id == seed.org_id,
                AuditEvent.action == MDM_IMPORT_EXPIRED,
            )
        ).all()
        assert len(events) == 1
        event = events[0]
        assert event.actor_user_id == seed.ctx.user_id
        assert event.resource_type == "import_job"
        assert event.resource_id == str(job.id)
        assert event.outcome == "success"
        assert event.metadata_ is not None
        assert event.metadata_["previous_status"] == "uploaded"
        assert event.metadata_["abandonment_window_days"] == 90
        assert event.metadata_["rows_cleared"] == 1
        assert "EXPIRE" not in str(event.metadata_)
        assert "factor_to_canonical" not in str(event.metadata_)

        # Idempotent: a second run mutates nothing and writes no second event.
        again = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        assert again.abandoned_jobs_expired == 0
        assert _audit_count(session, seed.org_id, MDM_IMPORT_EXPIRED) == 1
    finally:
        session.close()


def test_expiration_audit_failure_rolls_back_transition_and_payload(db_engine, monkeypatch) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job = _upload(session, seed.ctx)
        imports.handle_preview_import(session, seed.ctx, job_id=job.id)
        _age(session, job.id, days=91)
        row = _rows(session, job.id)[0]
        payload_before = row.payload
        assert payload_before is not None

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=30)
        session.rollback()
        monkeypatch.undo()
        session.expire_all()

        job_after = session.get(ImportJob, job.id)
        assert job_after is not None and job_after.status == "preview_ready"
        row_after = _rows(session, job.id)[0]
        assert row_after.status == "pending"
        assert row_after.payload is not None
        assert _audit_count(session, seed.org_id, MDM_IMPORT_EXPIRED) == 0
    finally:
        session.close()


def test_validation_failed_and_terminal_jobs_are_not_expired_by_d10(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        bad = b"code,name,dimension_code,factor_to_canonical\nBAD,Bad,weight,1\n"
        validation_failed = imports.handle_create_import(
            session, seed.ctx, entity_type="unit", file_name="bad.csv", content=bad
        )
        imports.handle_preview_import(session, seed.ctx, job_id=validation_failed.id)
        _age(session, validation_failed.id, days=400)

        failed_id = _failed_row_job(session, seed.ctx)
        _age(session, failed_id, days=400)

        out = imports.handle_purge_import_payloads(session, seed.ctx, older_than_days=3650)
        assert out.abandoned_jobs_expired == 0
        session.expire_all()
        assert session.get(ImportJob, validation_failed.id).status == "validation_failed"
        assert session.get(ImportJob, failed_id).status in {"failed", "completed_with_errors"}
    finally:
        session.close()
