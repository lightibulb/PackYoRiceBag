# P2.4 audit atomicity + P7 precision + ADR-028 inactive-org policy.
#
# P24-16: migration 0016's fn_organization_status() refuses org deactivation
# while an ACTIVE branch exists, and fn_branch_status() refuses branch
# deactivation while an ACTIVE warehouse exists. The inactive-org scenario must
# therefore walk warehouse -> branch -> org, exactly as the accepted P1 suite
# (tests/integration/test_inactive_org_policy.py) does.
#
# P24-17: the status helpers use THREE LITERAL statements. An earlier version
# interpolated the table name into an f-string, which ruff S608 correctly
# rejects as a SQL-construction hazard. The rule was not suppressed; the dynamic
# construction was removed.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application import location_queries as queries
from pyrb.modules.org.application.commands import locations
from pyrb.modules.org.application.errors import (
    LocationWarehouseInactiveError,
    OrganizationInactiveError,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)

# Literal SQL only. No identifier is ever interpolated into a statement.
_WAREHOUSE_STATUS = text("UPDATE org.warehouse SET status = :s WHERE id = :i")
_BRANCH_STATUS = text("UPDATE org.branch SET status = :s WHERE id = :i")
_ORGANIZATION_STATUS = text("UPDATE org.organization SET status = :s WHERE id = :i")


def _uniq(prefix: str) -> str:
    """Random tail of UUIDv7, never the timestamp prefix (P24-13)."""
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
        elif name == "organization_id":
            kwargs[name] = provided["organization_id"]
        elif name == "branch_id":
            kwargs[name] = provided["branch_id"]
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
            login_identity=f"a24-{uuid7()}@example.com",
            password_hash=hash_password("a24-password"),
            display_name="A24",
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
            name="A24",
            status="active",
        )
        branch = _insert(
            session,
            Branch,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            code=_uniq("B"),
            name="Main",
            status="active",
        )
        warehouse = _insert(
            session,
            Warehouse,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=_uniq("W"),
            name="WH01",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, branch.id, warehouse.id, ctx
    finally:
        session.close()


def _counts(session, org_id):
    return (
        session.execute(
            select(func.count())
            .select_from(StorageLocation)
            .where(StorageLocation.organization_id == org_id)
        ).scalar_one(),
        session.execute(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
        ).scalar_one(),
    )


def _set_warehouse_status(session: SASession, warehouse_id, status: str) -> None:
    session.execute(_WAREHOUSE_STATUS, {"s": status, "i": warehouse_id})
    session.commit()


def _set_branch_status(session: SASession, branch_id, status: str) -> None:
    session.execute(_BRANCH_STATUS, {"s": status, "i": branch_id})
    session.commit()


def _set_organization_status(session: SASession, org_id, status: str) -> None:
    session.execute(_ORGANIZATION_STATUS, {"s": status, "i": org_id})
    session.commit()


def test_audit_failure_rolls_back_and_unknown_integrity_observable(db_engine, monkeypatch) -> None:
    factory, org_id, _branch_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="DOOM",
                name="Doomed",
                location_type="zone",
                purpose="storage",
            )
        session.rollback()
        monkeypatch.undo()
        assert _counts(session, org_id) == (0, 0)

        import pyrb.modules.org.application.commands.locations as module

        def bad_spec(**kw):
            kw["category"] = "invalid_category"
            return user_action_spec(**kw)

        monkeypatch.setattr(module, "user_action_spec", bad_spec)
        with pytest.raises(IntegrityError):
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="BAD",
                name="Bad audit",
                location_type="zone",
                purpose="storage",
            )
        monkeypatch.undo()
        assert _counts(session, org_id) == (0, 0)
        locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="OK",
            name="Ok",
            location_type="zone",
            purpose="storage",
        )
        assert _counts(session, org_id) == (1, 1)
    finally:
        session.close()


def test_inactive_warehouse_and_inactive_org_policies(db_engine) -> None:
    """Reads survive both deactivations; writes are refused.

    P24-16: the deactivation order is warehouse -> branch -> org because the
    0016 lifecycle triggers block a parent while an active child exists.
    Locations are NOT cascaded: effective usability = warehouse active AND every
    ancestor active AND the location active.
    """
    factory, org_id, branch_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        root = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        # 1. Warehouse inactive: new locations refused, existing ones readable.
        _set_warehouse_status(session, warehouse_id, "inactive")
        with pytest.raises(LocationWarehouseInactiveError):
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="Z02",
                name="Zone 2",
                location_type="zone",
                purpose="storage",
            )
        session.rollback()
        assert queries.get_location(session, root.id, org_id) is not None
        # 2. Branch inactive (permitted: no active warehouse remains).
        _set_branch_status(session, branch_id, "inactive")
        # 3. Organization inactive (permitted: no active branch remains).
        _set_organization_status(session, org_id, "inactive")
        with pytest.raises(OrganizationInactiveError):
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="Z03",
                name="Zone 3",
                location_type="zone",
                purpose="storage",
            )
        session.rollback()
        with pytest.raises(OrganizationInactiveError):
            locations.handle_set_location_active(session, ctx, location_id=root.id, active=False)
        session.rollback()
        # ADR-028: reads remain available on an inactive organization.
        assert queries.get_location(session, root.id, org_id) is not None
        assert len(queries.list_locations(session, org_id, warehouse_id)) == 1
        assert queries.get_ancestors(session, org_id, root.id) == []
    finally:
        session.close()
