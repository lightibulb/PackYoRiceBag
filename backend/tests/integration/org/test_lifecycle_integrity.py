# Batch C lifecycle integrity. Real PostgreSQL. Marker db.
# Actors are real iam.user rows because org commands write audit events.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.application.errors import (
    BranchHasActiveWarehousesError,
    BranchInactiveError,
    BranchNotFoundError,
    OrganizationInactiveError,
    SingleBranchPostureError,
    WarehouseNotFoundError,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL = frozenset(
    {
        perms.BRANCHES_CREATE,
        perms.BRANCHES_UPDATE,
        perms.BRANCHES_DEACTIVATE,
        perms.WAREHOUSES_CREATE,
        perms.WAREHOUSES_UPDATE,
        perms.WAREHOUSES_DEACTIVATE,
    }
)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"actor-{uuid7()}@example.com",
        password_hash=hash_password("actor-password"),
        display_name="Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _ctx(session, org_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=ALL)


def _org(session, code: str) -> Organization:
    org = Organization(id=uuid7(), code=code, name=code, status="active")
    session.add(org)
    session.commit()
    return org


@pytest.mark.db
def test_branch_deactivation_is_blocked_by_active_warehouse(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, f"life-{uuid7()}")
        ctx = _ctx(session, org.id)
        branch = branches.handle_create_branch(session, ctx, code="B1", name="B1")
        wh = warehouses.handle_create_warehouse(
            session, ctx, branch_id=branch.id, code="W1", name="W1"
        )

        with pytest.raises(BranchHasActiveWarehousesError):
            branches.handle_deactivate_branch(session, ctx, branch_id=branch.id)
        session.rollback()

        session.refresh(branch)
        session.refresh(wh)
        assert branch.status == "active"
        assert wh.status == "active"

        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        branches.handle_deactivate_branch(session, ctx, branch_id=branch.id)
        session.refresh(branch)
        assert branch.status == "inactive"
    finally:
        session.close()


@pytest.mark.db
def test_inactive_branch_rejects_new_and_activated_warehouses(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, f"inact-{uuid7()}")
        ctx = _ctx(session, org.id)
        branch = branches.handle_create_branch(session, ctx, code="B2", name="B2")
        wh = warehouses.handle_create_warehouse(
            session, ctx, branch_id=branch.id, code="W2", name="W2"
        )
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        branches.handle_deactivate_branch(session, ctx, branch_id=branch.id)

        with pytest.raises(BranchInactiveError):
            warehouses.handle_create_warehouse(
                session, ctx, branch_id=branch.id, code="W3", name="W3"
            )
        session.rollback()

        with pytest.raises(BranchInactiveError):
            warehouses.handle_activate_warehouse(session, ctx, warehouse_id=wh.id)
        session.rollback()

        session.refresh(wh)
        assert wh.status == "inactive"
    finally:
        session.close()


@pytest.mark.db
def test_inactive_organization_rejects_ordinary_lifecycle_operations(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, f"orgin-{uuid7()}")
        ctx = _ctx(session, org.id)
        branch = branches.handle_create_branch(session, ctx, code="B4", name="B4")
        wh = warehouses.handle_create_warehouse(
            session, ctx, branch_id=branch.id, code="W4", name="W4"
        )
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        branches.handle_deactivate_branch(session, ctx, branch_id=branch.id)

        session.execute(
            text("UPDATE org.organization SET status = 'inactive' WHERE id = :id"),
            {"id": org.id},
        )
        session.commit()

        with pytest.raises(OrganizationInactiveError):
            branches.handle_create_branch(session, ctx, code="B5", name="B5")
        session.rollback()

        with pytest.raises(OrganizationInactiveError):
            branches.handle_activate_branch(session, ctx, branch_id=branch.id)
        session.rollback()

        with pytest.raises(OrganizationInactiveError):
            warehouses.handle_activate_warehouse(session, ctx, warehouse_id=wh.id)
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_single_branch_posture_blocks_second_active_branch_and_reactivation(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, f"single-{uuid7()}")
        ctx = _ctx(session, org.id)
        first = branches.handle_create_branch(session, ctx, code="B1", name="First")

        with pytest.raises(SingleBranchPostureError):
            branches.handle_create_branch(session, ctx, code="B2", name="Second")
        session.rollback()
        assert first.status == "active"

        branches.handle_deactivate_branch(session, ctx, branch_id=first.id)
        session.refresh(first)
        assert first.status == "inactive"
        second = branches.handle_create_branch(session, ctx, code="B2", name="Second")

        with pytest.raises(SingleBranchPostureError):
            branches.handle_activate_branch(session, ctx, branch_id=first.id)
        session.rollback()
        session.refresh(first)
        session.refresh(second)
        assert first.status == "inactive"
        assert second.status == "active"
    finally:
        session.close()


@pytest.mark.db
def test_invalid_status_values_are_rejected_by_database(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, f"status-{uuid7()}")
        branch = Branch(
            id=uuid7(),
            organization_id=org.id,
            code="BAD",
            name="BAD",
            status="bogus",
        )
        session.add(branch)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_cross_tenant_lifecycle_operations_are_rejected(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a = _org(session, f"A-{uuid7()}")
        org_b = _org(session, f"B-{uuid7()}")
        ctx_a = _ctx(session, org_a.id)
        ctx_b = _ctx(session, org_b.id)
        branch_a = branches.handle_create_branch(session, ctx_a, code="BA", name="BA")
        wh_a = warehouses.handle_create_warehouse(
            session, ctx_a, branch_id=branch_a.id, code="WA", name="WA"
        )

        with pytest.raises(BranchNotFoundError):
            warehouses.handle_create_warehouse(
                session,
                ctx_b,
                branch_id=branch_a.id,
                code="XB",
                name="XB",
            )
        session.rollback()

        with pytest.raises(BranchNotFoundError):
            branches.handle_deactivate_branch(session, ctx_b, branch_id=branch_a.id)
        session.rollback()

        with pytest.raises(WarehouseNotFoundError):
            warehouses.handle_deactivate_warehouse(session, ctx_b, warehouse_id=wh_a.id)
        session.rollback()

        session.refresh(branch_a)
        session.refresh(wh_a)
        assert branch_a.status == "active"
        assert wh_a.status == "active"
    finally:
        session.close()
