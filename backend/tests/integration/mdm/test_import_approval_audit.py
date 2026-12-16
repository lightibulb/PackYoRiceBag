# P2R-F4 regression: approval is a distinct, atomic, attributable governance event.
# Real PostgreSQL. The approver is deliberately NOT the uploader.
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import select

from pyrb.modules.iam import AuthorizationDeniedError
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_errors import ImportStateError
from pyrb.modules.mdm.infrastructure.import_models import ImportJob
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_IMPORT_APPROVED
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
GOOD_CSV = b"code,name,dimension_code,factor_to_canonical\nMAUND,Maund,mass,37.32417216\n"
BAD_CSV = b"code,name,dimension_code,factor_to_canonical\nBAD,Bad,weight,1\n"


@dataclass(frozen=True)
class Seed:
    factory: Any
    org_id: Any
    uploader: AuthorizationContext
    approver: AuthorizationContext
    job_id: Any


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


def _user(session, label):
    row = User(
        id=uuid7(),
        login_identity=f"ap25-{uuid7()}@example.com",
        password_hash=hash_password("ap25-password"),
        display_name=label,
        is_active=True,
    )
    session.add(row)
    session.commit()
    return row


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        uploader = _user(session, "Uploader")
        approver = _user(session, "Approver")
        org = _insert(
            session,
            Organization,
            uploader.id,
            id=uuid7(),
            code=_uniq("O"),
            name="AP25",
            status="active",
        )
        up_ctx = AuthorizationContext(user_id=uploader.id, org_id=org.id, permissions=ALL)
        ap_ctx = AuthorizationContext(
            user_id=approver.id,
            org_id=org.id,
            permissions=frozenset({perms.IMPORTS_EXECUTE}),
        )
        job = imports.handle_create_import(
            session, up_ctx, entity_type="unit", file_name="a.csv", content=GOOD_CSV
        )
        imports.handle_preview_import(session, up_ctx, job_id=job.id)
        return Seed(factory, org.id, up_ctx, ap_ctx, job.id)
    finally:
        session.close()


def _approvals(session, org_id):
    return (
        session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == org_id, AuditEvent.action == MDM_IMPORT_APPROVED
            )
        )
        .scalars()
        .all()
    )


def test_approval_emits_one_event_attributed_to_the_approver(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        assert _approvals(session, seed.org_id) == []
        approved = imports.handle_approve_import(session, seed.approver, job_id=seed.job_id)
        assert approved.status == "approved"
        assert approved.approved_by_id == seed.approver.user_id
        assert approved.approved_at is not None
        events = _approvals(session, seed.org_id)
        assert len(events) == 1
        assert events[0].actor_user_id == seed.approver.user_id
        assert events[0].actor_user_id != seed.uploader.user_id
        assert events[0].org_id == seed.org_id
        assert events[0].category == "business"
    finally:
        session.close()


def test_approval_metadata_carries_no_raw_csv_content(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        imports.handle_approve_import(session, seed.approver, job_id=seed.job_id)
        metadata = _approvals(session, seed.org_id)[0].metadata_
        assert metadata["entity_type"] == "unit"
        blob = str(metadata)
        assert "MAUND" not in blob
        assert "37.32417216" not in blob
        assert "factor_to_canonical" not in blob
    finally:
        session.close()


def test_audit_failure_rolls_back_the_approval(db_engine, monkeypatch) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            imports.handle_approve_import(session, seed.approver, job_id=seed.job_id)
        session.rollback()
        monkeypatch.undo()
        session.expire_all()
        job = session.get(ImportJob, seed.job_id)
        assert job.status == "preview_ready", "approval must not survive audit failure"
        assert job.approved_by_id is None
        assert job.approved_at is None
        assert _approvals(session, seed.org_id) == []
    finally:
        session.close()


def test_unauthorized_actor_cannot_approve(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        reader = AuthorizationContext(
            user_id=seed.uploader.user_id,
            org_id=seed.org_id,
            permissions=frozenset({perms.IMPORTS_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_approve_import(session, reader, job_id=seed.job_id)
        session.rollback()
        session.expire_all()
        assert session.get(ImportJob, seed.job_id).status == "preview_ready"
        assert _approvals(session, seed.org_id) == []
    finally:
        session.close()


def test_reapproving_an_approved_job_emits_no_second_event(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        imports.handle_approve_import(session, seed.approver, job_id=seed.job_id)
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(session, seed.approver, job_id=seed.job_id)
        session.rollback()
        assert len(_approvals(session, seed.org_id)) == 1
    finally:
        session.close()


def test_job_with_blocked_rows_cannot_be_approved(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        bad = imports.handle_create_import(
            session,
            seed.uploader,
            entity_type="unit",
            file_name="b.csv",
            content=BAD_CSV,
        )
        previewed = imports.handle_preview_import(session, seed.uploader, job_id=bad.id)
        assert previewed.status == "validation_failed"
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(session, seed.approver, job_id=bad.id)
        session.rollback()
        assert _approvals(session, seed.org_id) == []
    finally:
        session.close()
