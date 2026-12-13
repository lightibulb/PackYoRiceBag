# P2.4 location lifecycle. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application.commands import locations
from pyrb.modules.org.application.errors import (
    LocationConflictError,
    LocationHasActiveChildrenError,
    LocationInvalidError,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.audit.catalogue import (
    ORG_STORAGE_LOCATION_CREATED,
    ORG_STORAGE_LOCATION_DEACTIVATED,
    ORG_STORAGE_LOCATION_REACTIVATED,
    ORG_STORAGE_LOCATION_UPDATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _insert(session, model, actor_id, **provided):
    """Auto-fill any NOT NULL column the P1.3 models require but this test does
    not name, so the helper survives schema details it cannot see."""
    kwargs = dict(provided)
    for column in model.__table__.columns:
        if column.name in kwargs:
            continue
        if column.nullable or column.default is not None:
            continue
        if column.server_default is not None:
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
            kwargs[name] = f"C{uuid7().hex[-16:].upper()}"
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
            login_identity=f"p24-{uuid7()}@example.com",
            password_hash=hash_password("p24-password"),
            display_name="P24",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=f"O{uuid7().hex[-16:].upper()}",
            name="P24 Org",
            status="active",
        )
        branch = _insert(
            session,
            Branch,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            code=f"B{uuid7().hex[-16:].upper()}",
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
            code=f"W{uuid7().hex[-16:].upper()}",
            name="WH01",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, warehouse.id, ctx
    finally:
        session.close()


def _count(session, org_id, action):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def _root(session, ctx, warehouse_id, **kw):
    params = {
        "warehouse_id": warehouse_id,
        "code": "Z01",
        "name": "  Paddy   Zone ",
        "location_type": "zone",
        "purpose": "storage",
    }
    params.update(kw)
    return locations.handle_create_location(session, ctx, **params)


def test_create_update_and_advisory_free_code_uniqueness(db_engine) -> None:
    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        root = _root(session, ctx, warehouse_id)
        assert root.code == "Z01"
        assert root.name == "Paddy Zone"
        assert root.parent_id is None
        assert root.status == "active"
        assert root.created_by_id == ctx.user_id
        assert _count(session, org_id, ORG_STORAGE_LOCATION_CREATED) == 1
        with pytest.raises(LocationConflictError):
            _root(session, ctx, warehouse_id, code="z01", name="Dup")
        session.rollback()
        updated = locations.handle_update_location(
            session,
            ctx,
            location_id=root.id,
            changes={"name": "Zone A", "purpose": "receiving", "floor_level": 2},
        )
        assert updated.name == "Zone A"
        assert updated.purpose == "receiving"
        assert updated.floor_level == 2
        assert _count(session, org_id, ORG_STORAGE_LOCATION_UPDATED) == 1
        locations.handle_update_location(
            session, ctx, location_id=root.id, changes={"name": "Zone A"}
        )
        assert _count(session, org_id, ORG_STORAGE_LOCATION_UPDATED) == 1
    finally:
        session.close()


def test_invalid_payloads_write_nothing(db_engine) -> None:
    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        for bad in (
            {"location_type": "other"},
            {"purpose": "quarantine"},
            {"code": "has space"},
            {"name": "   "},
            {"floor_level": 201},
        ):
            with pytest.raises(LocationInvalidError):
                _root(session, ctx, warehouse_id, **bad)
            session.rollback()
        assert (
            session.execute(
                select(func.count())
                .select_from(StorageLocation)
                .where(StorageLocation.organization_id == org_id)
            ).scalar_one()
            == 0
        )
    finally:
        session.close()


def test_deactivation_rules_and_history_preserved(db_engine) -> None:
    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        root = _root(session, ctx, warehouse_id)
        child = _root(
            session,
            ctx,
            warehouse_id,
            code="R01",
            name="Rack",
            location_type="rack",
            parent_id=root.id,
        )
        with pytest.raises(LocationHasActiveChildrenError):
            locations.handle_set_location_active(session, ctx, location_id=root.id, active=False)
        session.rollback()
        off_child = locations.handle_set_location_active(
            session, ctx, location_id=child.id, active=False
        )
        assert off_child.status == "inactive"
        stamp = off_child.deactivated_at
        assert stamp is not None
        locations.handle_set_location_active(session, ctx, location_id=child.id, active=False)
        assert _count(session, org_id, ORG_STORAGE_LOCATION_DEACTIVATED) == 1
        off_root = locations.handle_set_location_active(
            session, ctx, location_id=root.id, active=False
        )
        assert off_root.status == "inactive"
        on_root = locations.handle_set_location_active(
            session, ctx, location_id=root.id, active=True
        )
        assert on_root.status == "active"
        assert on_root.deactivated_at == stamp or on_root.deactivated_at is not None
        on_child = locations.handle_set_location_active(
            session, ctx, location_id=child.id, active=True
        )
        assert on_child.status == "active"
        assert _count(session, org_id, ORG_STORAGE_LOCATION_REACTIVATED) == 2
    finally:
        session.close()


def test_scope_and_type_immutable_via_direct_sql(db_engine) -> None:
    factory, _org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        root = _root(session, ctx, warehouse_id)
        for stmt, params in (
            ("UPDATE org.storage_location SET location_type = 'bin' WHERE id = :i", {"i": root.id}),
            (
                "UPDATE org.storage_location SET warehouse_id = :w WHERE id = :i",
                {"w": uuid7(), "i": root.id},
            ),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                session.execute(text(stmt), params)
                session.flush()
            session.rollback()
            assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        session.expire_all()
        assert session.get(StorageLocation, root.id).location_type == "zone"
    finally:
        session.close()


def test_direct_command_invocation_requires_capability(db_engine) -> None:
    from pyrb.modules.iam import AuthorizationDeniedError

    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        weak = AuthorizationContext(
            user_id=ctx.user_id,
            org_id=org_id,
            permissions=frozenset({perms.LOCATIONS_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            locations.handle_create_location(
                session,
                weak,
                warehouse_id=warehouse_id,
                code="Z09",
                name="No cap",
                location_type="zone",
                purpose="storage",
            )
        session.rollback()
    finally:
        session.close()
