# P2.4 hierarchy: optional levels, cycles, depth, leaf parents, reparenting,
# deterministic traversal. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application import location_queries as queries
from pyrb.modules.org.application.commands import locations
from pyrb.modules.org.application.errors import (
    LocationCycleError,
    LocationDepthError,
    LocationHasChildrenError,
    LocationLeafParentError,
    LocationParentInactiveError,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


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
            kwargs[name] = f"C{uuid7().hex[:12].upper()}"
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
            login_identity=f"h24-{uuid7()}@example.com",
            password_hash=hash_password("h24-password"),
            display_name="H24",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=f"O{uuid7().hex[:10].upper()}",
            name="H24",
            status="active",
        )
        branch = _insert(
            session,
            Branch,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            code=f"B{uuid7().hex[:10].upper()}",
            name="Main",
            status="active",
        )
        wh1 = _insert(
            session,
            Warehouse,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=f"W{uuid7().hex[:10].upper()}",
            name="WH01",
            status="active",
        )
        wh2 = _insert(
            session,
            Warehouse,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=f"W{uuid7().hex[:10].upper()}",
            name="WH02",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, wh1.id, wh2.id, ctx
    finally:
        session.close()


def _make(session, ctx, warehouse_id, code, location_type, parent_id=None, purpose="storage"):
    return locations.handle_create_location(
        session,
        ctx,
        warehouse_id=warehouse_id,
        code=code,
        name=code,
        location_type=location_type,
        purpose=purpose,
        parent_id=parent_id,
    )


def test_optional_levels_and_deterministic_traversal(db_engine) -> None:
    factory, org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        # Layout A: zone -> rack -> shelf -> bin (4 levels, no section/room).
        zone = _make(session, ctx, wh1, "Z01", "zone")
        rack = _make(session, ctx, wh1, "R02", "rack", zone.id)
        shelf = _make(session, ctx, wh1, "S03", "shelf", rack.id)
        bin_loc = _make(session, ctx, wh1, "B05", "bin", shelf.id)
        # Layout B: area -> floor_location (2 levels, different shape).
        area = _make(session, ctx, wh1, "A01", "area", purpose="receiving")
        floor = _make(session, ctx, wh1, "F01", "floor_location", area.id)
        ancestors = queries.get_ancestors(session, org_id, bin_loc.id)
        assert [a.code for a in ancestors] == ["S03", "R02", "Z01"]
        subtree = queries.get_subtree(session, org_id, zone.id)
        assert [n.location.code for n in subtree] == ["Z01", "R02", "S03", "B05"]
        assert [n.depth for n in subtree] == [0, 1, 2, 3]
        roots = queries.list_locations(session, org_id, wh1, roots_only=True)
        assert [r.code for r in roots] == ["A01", "Z01"]
        children = queries.list_locations(session, org_id, wh1, parent_id=zone.id)
        assert [c.code for c in children] == ["R02"]
        assert queries.get_subtree(session, org_id, floor.id)[0].depth == 0
    finally:
        session.close()


def test_self_parent_cycle_leaf_and_cross_warehouse_rejected(db_engine) -> None:
    from pyrb.modules.org.application.errors import LocationInvalidError

    factory, _org_id, wh1, wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        zone = _make(session, ctx, wh1, "Z01", "zone")
        rack = _make(session, ctx, wh1, "R01", "rack", zone.id)
        bin_loc = _make(session, ctx, wh1, "B01", "bin", rack.id)
        other = _make(session, ctx, wh2, "Z01", "zone")
        with pytest.raises(LocationCycleError):
            locations.handle_reparent_location(session, ctx, location_id=zone.id, parent_id=zone.id)
        session.rollback()
        with pytest.raises(LocationHasChildrenError):
            locations.handle_reparent_location(session, ctx, location_id=zone.id, parent_id=rack.id)
        session.rollback()
        with pytest.raises(LocationLeafParentError):
            _make(session, ctx, wh1, "B01-SUB", "bin", bin_loc.id)
        session.rollback()
        with pytest.raises(LocationInvalidError):
            _make(session, ctx, wh1, "X01", "rack", other.id)
        session.rollback()
        # A childless node CAN move; codes are never rewritten.
        moved = locations.handle_reparent_location(
            session, ctx, location_id=bin_loc.id, parent_id=zone.id
        )
        assert moved.parent_id == zone.id
        assert moved.code == "B01"
        back = locations.handle_reparent_location(
            session, ctx, location_id=bin_loc.id, parent_id=None
        )
        assert back.parent_id is None
    finally:
        session.close()


def test_inactive_parent_and_depth_cap(db_engine) -> None:
    factory, org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        parent = _make(session, ctx, wh1, "Z01", "zone")
        leaf = _make(session, ctx, wh1, "R01", "rack", parent.id)
        locations.handle_set_location_active(session, ctx, location_id=leaf.id, active=False)
        locations.handle_set_location_active(session, ctx, location_id=parent.id, active=False)
        with pytest.raises(LocationParentInactiveError):
            _make(session, ctx, wh1, "R02", "rack", parent.id)
        session.rollback()
        # Build the maximum chain: 8 levels (7 ancestors) then reject the 9th.
        chain = [_make(session, ctx, wh1, "L0", "zone")]
        for level in range(1, 8):
            kind = "bin" if level == 7 else "section"
            chain.append(_make(session, ctx, wh1, f"L{level}", kind, chain[-1].id))
        assert len(queries.get_ancestors(session, org_id, chain[-1].id)) == 7
        with pytest.raises(LocationDepthError):
            _make(session, ctx, wh1, "L8", "rack", chain[-2].id)
        session.rollback()
    finally:
        session.close()


def test_cycle_rejected_by_trigger_via_direct_sql(db_engine) -> None:
    factory, _org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        a = _make(session, ctx, wh1, "A", "zone")
        b = _make(session, ctx, wh1, "B", "section", a.id)
        with pytest.raises((IntegrityError, ProgrammingError)) as caught:
            session.execute(
                text("UPDATE org.storage_location SET parent_id = :c WHERE id = :p"),
                {"c": b.id, "p": a.id},
            )
            session.flush()
        session.rollback()
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        assert "org.storage_location_cycle" in str(caught.value.orig)
    finally:
        session.close()
