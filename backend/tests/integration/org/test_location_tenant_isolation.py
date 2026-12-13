# P2.4 security: cross-tenant IDOR; composite-FK proof via INSERT with EXACT
# constraint names (P22-15: UPDATEs are intercepted by triggers, INSERTs reach
# the FK). No "" escape hatch.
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
    LocationNotFoundError,
    WarehouseNotFoundError,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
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
            kwargs[name] = f"C{uuid7().hex[-16:].upper()}"
        elif name == "name":
            kwargs[name] = "Auto"
        else:
            raise AssertionError(f"unexpected required column {model.__name__}.{name}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _org_with_warehouse(session, label):
    actor = User(
        id=uuid7(),
        login_identity=f"t24-{uuid7()}@example.com",
        password_hash=hash_password("t24-password"),
        display_name=label,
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
        name="Same Name",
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
        code="WH01",
        name="WH01",
        status="active",
    )
    ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
    return org.id, warehouse.id, ctx


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a, wh_a, ctx_a = _org_with_warehouse(session, "A")
        org_b, wh_b, ctx_b = _org_with_warehouse(session, "B")
        # Identical warehouse codes AND identical location codes in both orgs.
        a_root = locations.handle_create_location(
            session,
            ctx_a,
            warehouse_id=wh_a,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        a_child = locations.handle_create_location(
            session,
            ctx_a,
            warehouse_id=wh_a,
            code="R01",
            name="Rack",
            location_type="rack",
            purpose="storage",
            parent_id=a_root.id,
        )
        b_root = locations.handle_create_location(
            session,
            ctx_b,
            warehouse_id=wh_b,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        return (factory, org_a, org_b, wh_a, wh_b, ctx_a, ctx_b, a_root.id, a_child.id, b_root.id)
    finally:
        session.close()


def test_same_codes_coexist_and_cross_tenant_access_denied(db_engine) -> None:
    (factory, org_a, org_b, wh_a, wh_b, _ctx_a, ctx_b, a_root, a_child, b_root) = _seed(db_engine)
    session = factory()
    try:
        assert queries.get_location(session, a_root, org_b) is None
        rows_b = queries.list_locations(session, org_b, wh_b)
        assert [r.id for r in rows_b] == [b_root]
        rows_a = queries.list_locations(session, org_a, wh_a, q="Z01")
        assert [r.id for r in rows_a] == [a_root]
        with pytest.raises(WarehouseNotFoundError):
            queries.list_locations(session, org_b, wh_a)
        with pytest.raises(LocationNotFoundError):
            queries.get_ancestors(session, org_b, a_child)
        with pytest.raises(LocationNotFoundError):
            queries.get_subtree(session, org_b, a_root)
        with pytest.raises(LocationNotFoundError):
            locations.handle_update_location(
                session, ctx_b, location_id=a_root, changes={"name": "Hacked"}
            )
        session.rollback()
        with pytest.raises(LocationNotFoundError):
            locations.handle_set_location_active(session, ctx_b, location_id=a_child, active=False)
        session.rollback()
        with pytest.raises(LocationNotFoundError):
            locations.handle_reparent_location(
                session, ctx_b, location_id=a_child, parent_id=b_root
            )
        session.rollback()
        with pytest.raises(WarehouseNotFoundError):
            locations.handle_create_location(
                session,
                ctx_b,
                warehouse_id=wh_a,
                code="X01",
                name="X",
                location_type="zone",
                purpose="storage",
            )
        session.rollback()
        session.expire_all()
        assert session.get(StorageLocation, a_root).name == "Zone"
    finally:
        session.close()


def test_cross_tenant_and_cross_warehouse_fks_rejected_by_insert(db_engine) -> None:
    (factory, org_a, org_b, wh_a, wh_b, ctx_a, ctx_b, a_root, _a_child, _b_root) = _seed(db_engine)
    session = factory()
    try:
        actor = ctx_b.user_id
        base = (
            "INSERT INTO org.storage_location "
            "(id, organization_id, warehouse_id, parent_id, code, name, "
            " location_type, purpose, created_by_id, updated_by_id) "
            "VALUES (:id, :org, :wh, :parent, :code, 'X', 'rack', 'storage', "
            " :actor, :actor)"
        )
        cases = (
            # Foreign warehouse for this organization.
            (
                {
                    "id": uuid7(),
                    "org": org_b,
                    "wh": wh_a,
                    "parent": None,
                    "code": "X1",
                    "actor": actor,
                },
                "fk_storage_location_warehouse_org",
            ),
            # Local warehouse, foreign-organization parent.
            (
                {
                    "id": uuid7(),
                    "org": org_b,
                    "wh": wh_b,
                    "parent": a_root,
                    "code": "X2",
                    "actor": actor,
                },
                "fk_storage_location_parent_org",
            ),
        )
        for params, constraint in cases:
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                session.execute(text(base), params)
                session.flush()
            name = integrity_constraint_name(caught.value)
            session.rollback()
            assert name == constraint, (constraint, name, str(caught.value.orig))
        # Same organization, different warehouse parent: the warehouse-scoped
        # composite FK rejects it. Create a second warehouse in org A first.
        wh_a2 = _insert(
            session,
            Warehouse,
            ctx_a.user_id,
            id=uuid7(),
            organization_id=org_a,
            branch_id=session.get(Warehouse, wh_a).branch_id,
            code="WH02",
            name="WH02",
            status="active",
        )
        with pytest.raises((IntegrityError, ProgrammingError)) as caught:
            session.execute(
                text(base),
                {
                    "id": uuid7(),
                    "org": org_a,
                    "wh": wh_a2.id,
                    "parent": a_root,
                    "code": "X3",
                    "actor": ctx_a.user_id,
                },
            )
            session.flush()
        name = integrity_constraint_name(caught.value)
        session.rollback()
        assert name == "fk_storage_location_parent_warehouse", (name, str(caught.value.orig))
    finally:
        session.close()
