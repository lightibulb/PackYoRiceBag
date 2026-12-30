"""Operational assurance status integration test (real PostgreSQL)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application import operations_status
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.audit import catalogue
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "record_ops_heartbeat.py"
pytestmark = [pytest.mark.db, pytest.mark.timeout(120)]


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("record_ops_heartbeat", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"ops-{uuid7()}@example.com",
            password_hash=hash_password("ops-password"),
            display_name="Ops User",
            is_active=True,
        )
        session.add(actor)
        org = Organization(
            id=uuid7(), code=f"OPS{uuid7().hex[-8:].upper()}", name="Ops Org", status="active"
        )
        session.add(org)
        session.flush()
        branch = Branch(
            id=uuid7(),
            organization_id=org.id,
            code=f"OB{uuid7().hex[-6:].upper()}",
            name="Main",
            status="active",
        )
        session.add(branch)
        session.commit()
        return factory, org.id
    finally:
        session.close()


@pytest.mark.db
def test_record_heartbeat_drives_operations_status_and_branch_warning(
    db_engine: Engine,
) -> None:
    factory, org_id = _seed(db_engine)
    script = _load_script()
    session = factory()
    try:
        event_id = script.record_heartbeat(
            session,
            org_id=org_id,
            kind="backup",
            outcome="success",
            detail="nightly encrypted backup verified",
        )
        assert event_id is not None
        status = operations_status.get_operations_status(
            session,
            org_id=org_id,
            environment="test",
            app_version="0.1.0",
        )
        assert status.backup.state == "fresh"
        assert status.backup.last_action == catalogue.OPS_BACKUP_COMPLETED
        assert status.backup.last_outcome == catalogue.OUTCOME_SUCCESS
        assert status.backup.detail == "nightly encrypted backup verified"
        assert status.retention.state == "never"
        assert status.restore_drill.state == "never"
        assert status.ingress.state == "never"
        assert status.branch_authorization.active_branch_count == 1
        assert status.branch_authorization.warning is False

        script.record_heartbeat(
            session,
            org_id=org_id,
            kind="ingress",
            outcome="failed",
            detail="probe rejected: application middleware only",
        )
        session.add(
            Branch(
                id=uuid7(),
                organization_id=org_id,
                code=f"OS{uuid7().hex[-6:].upper()}",
                name="Second",
                status="active",
            )
        )
        session.commit()
        status2 = operations_status.get_operations_status(
            session,
            org_id=org_id,
            environment="test",
            app_version="0.1.0",
        )
        assert status2.ingress.state == "failed"
        assert status2.ingress.last_action == catalogue.OPS_INGRESS_FAILED
        assert status2.branch_authorization.active_branch_count == 2
        assert status2.branch_authorization.warning is True
    finally:
        session.close()


@pytest.mark.db
def test_operations_status_is_org_scoped_and_rejects_missing_org(db_engine: Engine) -> None:
    factory, org_id = _seed(db_engine)
    other_org_id = uuid7()
    script = _load_script()
    session = factory()
    try:
        script.record_heartbeat(
            session, org_id=org_id, kind="retention", outcome="success", detail=None
        )
        status = operations_status.get_operations_status(
            session,
            org_id=other_org_id,
            environment="test",
            app_version="0.1.0",
        )
        assert status.retention.state == "never"
        with pytest.raises(ValueError, match="organization not found"):
            script.record_heartbeat(
                session,
                org_id=other_org_id,
                kind="backup",
                outcome="success",
                detail=None,
            )
    finally:
        session.close()
