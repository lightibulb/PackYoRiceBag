"""P1.3 tenant isolation and composite FK regressions. Real PostgreSQL.

Contexts carry the organization capabilities because Batch C added command-level
capability re-checks. These tests prove TENANT ISOLATION, not authorization;
denial without capability is proven in test_command_authorization.py.
Actors are real iam.user rows because org commands write audit events.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.application.errors import BranchNotFoundError
from pyrb.modules.org.infrastructure.models import (
    Branch,
    Organization,
    Warehouse,
)
from pyrb.platform.ids import uuid7

_CAPS = frozenset(
    {
        perms.BRANCHES_CREATE,
        perms.BRANCHES_DEACTIVATE,
        perms.WAREHOUSES_CREATE,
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


def _make_org(session, code: str) -> Organization:
    org = Organization(id=uuid7(), code=code, name=f"Org {code}", status="active")
    session.add(org)
    session.commit()
    return org


def _make_context(session, org_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=_CAPS)


@pytest.mark.db
def test_cross_tenant_branch_creation_is_rejected(db_session) -> None:
    org_a = _make_org(db_session, f"A-{uuid7()}")
    org_b = _make_org(db_session, f"B-{uuid7()}")
    ctx_a = _make_context(db_session, org_a.id)
    ctx_b = _make_context(db_session, org_b.id)
    branch_a = branches.handle_create_branch(db_session, ctx_a, code="BR-A", name="Branch A")
    with pytest.raises(BranchNotFoundError):
        branches.handle_deactivate_branch(db_session, ctx_b, branch_id=branch_a.id)


@pytest.mark.db
def test_warehouse_cannot_reference_foreign_branch(db_session) -> None:
    org_a = _make_org(db_session, f"WA-{uuid7()}")
    org_b = _make_org(db_session, f"WB-{uuid7()}")
    ctx_a = _make_context(db_session, org_a.id)
    ctx_b = _make_context(db_session, org_b.id)
    branch_a = branches.handle_create_branch(db_session, ctx_a, code="BR-WA", name="Branch WA")
    with pytest.raises(BranchNotFoundError):
        warehouses.handle_create_warehouse(
            db_session,
            ctx_b,
            branch_id=branch_a.id,
            code="WH-CROSS",
            name="Cross WH",
        )


@pytest.mark.db
def test_composite_fk_prevents_warehouse_branch_org_mismatch(
    db_session,
) -> None:
    org_a = _make_org(db_session, f"DBA-{uuid7()}")
    org_b = _make_org(db_session, f"DBB-{uuid7()}")
    branch_a = Branch(
        id=uuid7(),
        organization_id=org_a.id,
        code="BR-DBA",
        name="Branch DBA",
        status="active",
    )
    db_session.add(branch_a)
    db_session.commit()

    bad_warehouse = Warehouse(
        id=uuid7(),
        organization_id=org_b.id,
        branch_id=branch_a.id,
        code="WH-BAD",
        name="Bad Warehouse",
        status="active",
    )
    db_session.add(bad_warehouse)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.db
def test_membership_org_fk_enforced(db_session) -> None:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import Membership, User

    user = User(
        id=uuid7(),
        login_identity=f"fk-test-{uuid7()}@example.com",
        password_hash=hash_password("password"),
        display_name="FK Test",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    bad_membership = Membership(id=uuid7(), user_id=user.id, org_id=uuid7(), is_active=True)
    db_session.add(bad_membership)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
