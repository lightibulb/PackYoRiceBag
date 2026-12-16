# P2R-F10 regression: derived effective usability (Option B, additive).
# Real PostgreSQL. `status` is never mutated to produce effective_status.
from __future__ import annotations

import pytest
from sqlalchemy import text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.application import location_permissions as loc_perms
from pyrb.modules.org.application import location_queries as queries
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import locations, warehouses
from pyrb.modules.org.application.errors import LocationNotFoundError
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in loc_perms.PERMISSIONS) | frozenset(
    code for code, _ in org_perms.PERMISSIONS
)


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
            login_identity=f"e24-{uuid7()}@example.com",
            password_hash=hash_password("e24-password"),
            display_name="E24",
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
            name="E24",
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
            code="WH01",
            name="WH01",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        zone = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse.id,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        rack = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse.id,
            code="R01",
            name="Rack",
            location_type="rack",
            purpose="storage",
            parent_id=zone.id,
        )
        return factory, org.id, warehouse.id, ctx, zone.id, rack.id
    finally:
        session.close()


def test_active_warehouse_and_location_are_effectively_active(db_engine) -> None:
    factory, org_id, _wh, _ctx, zone_id, rack_id = _seed(db_engine)
    session = factory()
    try:
        for location_id in (zone_id, rack_id):
            view = queries.get_location(session, location_id, org_id)
            assert view is not None
            assert view.status == "active"
            assert view.effective_status == "active"
    finally:
        session.close()


def test_inactive_location_under_active_warehouse(db_engine) -> None:
    factory, org_id, _wh, ctx, zone_id, rack_id = _seed(db_engine)
    session = factory()
    try:
        locations.handle_set_location_active(session, ctx, location_id=rack_id, active=False)
        rack = queries.get_location(session, rack_id, org_id)
        zone = queries.get_location(session, zone_id, org_id)
        assert rack is not None and rack.effective_status == "inactive"
        assert zone is not None and zone.effective_status == "active"
    finally:
        session.close()


def test_warehouse_deactivation_flips_effective_without_mutating_status(db_engine) -> None:
    """Option A was NOT chosen: P1.3 deactivation still succeeds with active
    locations, and no location row is mutated. Only the derived value changes."""
    factory, org_id, warehouse_id, ctx, zone_id, rack_id = _seed(db_engine)
    session = factory()
    try:
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=warehouse_id)
        session.expire_all()
        for location_id in (zone_id, rack_id):
            row = session.get(StorageLocation, location_id)
            assert row.status == "active", "stored status must NOT be mutated"
            view = queries.get_location(session, location_id, org_id)
            assert view is not None
            assert view.status == "active"
            assert view.effective_status == "inactive"
        listed = queries.list_locations(session, org_id, warehouse_id)
        assert listed and all(v.effective_status == "inactive" for v in listed)
        subtree = queries.get_subtree(session, org_id, zone_id)
        assert subtree and all(n.location.effective_status == "inactive" for n in subtree)
        ancestors = queries.get_ancestors(session, org_id, rack_id)
        assert ancestors and all(a.effective_status == "inactive" for a in ancestors)

        warehouses.handle_activate_warehouse(session, ctx, warehouse_id=warehouse_id)
        session.expire_all()
        restored = queries.get_location(session, rack_id, org_id)
        assert restored is not None and restored.effective_status == "active"
    finally:
        session.close()


def test_inactive_ancestor_fails_closed_even_via_direct_sql(db_engine) -> None:
    """Application paths refuse to deactivate a parent with active children.
    Direct SQL can bypass that, so the ancestor walk must still fail closed."""
    factory, org_id, _wh, _ctx, zone_id, rack_id = _seed(db_engine)
    session = factory()
    try:
        session.execute(
            text("UPDATE org.storage_location SET status = 'inactive' WHERE id = :i"),
            {"i": zone_id},
        )
        session.commit()
        session.expire_all()
        rack_row = session.get(StorageLocation, rack_id)
        assert rack_row.status == "active"
        rack = queries.get_location(session, rack_id, org_id)
        assert rack is not None
        assert rack.status == "active"
        assert rack.effective_status == "inactive"
    finally:
        session.close()


def test_cross_tenant_location_still_not_found(db_engine) -> None:
    factory, _org_id, _wh, _ctx, zone_id, _rack = _seed(db_engine)
    session = factory()
    try:
        other = _insert(
            session,
            Organization,
            _ctx.user_id,
            id=uuid7(),
            code=_uniq("O"),
            name="Other",
            status="active",
        )
        assert queries.get_location(session, zone_id, other.id) is None
        with pytest.raises(LocationNotFoundError):
            queries.get_ancestors(session, other.id, zone_id)
    finally:
        session.close()


def test_command_results_report_authoritative_effective_status(db_engine) -> None:
    """A command result must not report 'active' under an inactive warehouse."""
    factory, org_id, warehouse_id, ctx, _zone, rack_id = _seed(db_engine)
    session = factory()
    try:
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=warehouse_id)
        updated = locations.handle_update_location(
            session, ctx, location_id=rack_id, changes={"name": "Renamed"}
        )
        view = queries.get_location(session, updated.id, org_id)
        assert view is not None
        assert view.name == "Renamed"
        assert view.effective_status == "inactive"
    finally:
        session.close()
