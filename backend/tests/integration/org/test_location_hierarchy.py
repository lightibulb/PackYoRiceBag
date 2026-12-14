# P2.4 hierarchy: optional levels, cycles, depth, leaf parents, reparenting,
# deterministic traversal. Real PostgreSQL.
#
# P24-13: fixture codes MUST use UUIDv7's RANDOM TAIL. hex[:10] is the top 40
# bits of the millisecond TIMESTAMP, so codes generated inside one 256ms window
# were identical and collided on uq_organization_code / uq_warehouse_org_code.
#
# P24-14: the depth chain must be NON-LEAF at every level, and the 9th level must
# be attempted under the DEEPEST node, or the leaf-parent rule fires instead.
#
# P24-15: handle_reparent_location checks has_children BEFORE the self-parent
# guard, so a node WITH children reports LocationHasChildrenError even when the
# requested parent is itself. Self-parent must be asserted on a CHILDLESS node.
# The guard order is pinned below rather than left accidental.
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
    LocationInvalidError,
    LocationLeafParentError,
    LocationParentInactiveError,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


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
            code=_uniq("O"),
            name="H24",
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
        wh1 = _insert(
            session,
            Warehouse,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=_uniq("W1"),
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
            code=_uniq("W2"),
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
        # Layout A: zone -> rack -> shelf -> bin (no section/room levels).
        zone = _make(session, ctx, wh1, "Z01", "zone")
        rack = _make(session, ctx, wh1, "R02", "rack", zone.id)
        shelf = _make(session, ctx, wh1, "S03", "shelf", rack.id)
        bin_loc = _make(session, ctx, wh1, "B05", "bin", shelf.id)
        # Layout B: area -> floor_location (a different, shallower shape).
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
    """P24-15: self-parent is asserted on a CHILDLESS node, because the
    has_children guard runs first and would otherwise mask the cycle guard."""
    factory, _org_id, wh1, wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        zone = _make(session, ctx, wh1, "Z01", "zone")
        rack = _make(session, ctx, wh1, "R01", "rack", zone.id)
        bin_loc = _make(session, ctx, wh1, "B01", "bin", rack.id)
        other = _make(session, ctx, wh2, "Z01", "zone")
        # Childless node: the self-parent guard IS reachable here.
        with pytest.raises(LocationCycleError):
            locations.handle_reparent_location(
                session, ctx, location_id=bin_loc.id, parent_id=bin_loc.id
            )
        session.rollback()
        # A node WITH children cannot move at all, whatever the target.
        with pytest.raises(LocationHasChildrenError):
            locations.handle_reparent_location(session, ctx, location_id=zone.id, parent_id=rack.id)
        session.rollback()
        with pytest.raises(LocationLeafParentError):
            _make(session, ctx, wh1, "B01-SUB", "bin", bin_loc.id)
        session.rollback()
        with pytest.raises(LocationInvalidError):
            _make(session, ctx, wh1, "X01", "rack", other.id)
        session.rollback()
        # A childless node CAN move; codes are never rewritten by a move.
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


def test_reparent_guard_order_reports_children_before_self_parent(db_engine) -> None:
    """Pin the documented order (P24-05 / P24-15) so it cannot drift silently.

    A node with children is refused for ANY target, including itself. This is a
    deliberate, deterministic refusal, not a missing cycle check: the cycle guard
    is proven separately on a childless node and by the DB trigger.
    """
    factory, _org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        parent = _make(session, ctx, wh1, "Z01", "zone")
        _make(session, ctx, wh1, "R01", "rack", parent.id)
        with pytest.raises(LocationHasChildrenError):
            locations.handle_reparent_location(
                session, ctx, location_id=parent.id, parent_id=parent.id
            )
        session.rollback()
    finally:
        session.close()


def test_inactive_parent_rejects_children(db_engine) -> None:
    factory, _org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        parent = _make(session, ctx, wh1, "Z01", "zone")
        leaf = _make(session, ctx, wh1, "R01", "rack", parent.id)
        locations.handle_set_location_active(session, ctx, location_id=leaf.id, active=False)
        locations.handle_set_location_active(session, ctx, location_id=parent.id, active=False)
        with pytest.raises(LocationParentInactiveError):
            _make(session, ctx, wh1, "R02", "rack", parent.id)
        session.rollback()
    finally:
        session.close()


def test_depth_cap_allows_eight_levels_and_rejects_the_ninth(db_engine) -> None:
    """P24-14: every chain node is NON-LEAF, so the 9th level exercises the
    DEPTH rule rather than the leaf-parent rule.

    L0 has 0 ancestors ... L7 has 7 (the maximum). A child of L7 would have 8,
    which both the app check (7 + 1 > 7) and the trigger (depth > 7) reject.
    """
    factory, org_id, wh1, _wh2, ctx = _seed(db_engine)
    session = factory()
    try:
        chain = [_make(session, ctx, wh1, "L0", "zone")]
        for level in range(1, 8):
            chain.append(_make(session, ctx, wh1, f"L{level}", "section", chain[-1].id))
        assert len(chain) == 8
        assert len(queries.get_ancestors(session, org_id, chain[-1].id)) == 7
        with pytest.raises(LocationDepthError):
            _make(session, ctx, wh1, "L8", "section", chain[-1].id)
        session.rollback()
        stray = _make(session, ctx, wh1, "STRAY", "rack")
        with pytest.raises(LocationDepthError):
            locations.handle_reparent_location(
                session, ctx, location_id=stray.id, parent_id=chain[-1].id
            )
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
