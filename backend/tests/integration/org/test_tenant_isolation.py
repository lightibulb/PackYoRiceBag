"""P1.3 Tenant Isolation & Composite FK Regression Tests.

Verifies that Organization A cannot access, modify, or create resources
in Organization B, and that the database enforces branch/warehouse org consistency.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.ids import uuid7

# Batch C added command-level capability re-checks so the API route is not the
# only enforcement layer. These tests exercise TENANT ISOLATION and duplicate-code
# translation, not authorization, so their contexts carry the organization
# administration capabilities. Denial without capability is proven separately in
# test_command_authorization.py.
_ORG_CAPS = frozenset(
    {
        org_perms.BRANCHES_CREATE,
        org_perms.BRANCHES_DEACTIVATE,
        org_perms.WAREHOUSES_CREATE,
        org_perms.WAREHOUSES_DEACTIVATE,
    }
)


def _make_org(session, code: str) -> Organization:
    org = Organization(id=uuid7(), code=code, name=f"Org {code}", status="active")
    session.add(org)
    session.commit()
    return org


def _make_context(org_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=uuid7(), org_id=org_id, permissions=_ORG_CAPS)


@pytest.mark.db
def test_cross_tenant_branch_creation_is_rejected(iam_kit, db_session) -> None:
    org_a = _make_org(db_session, "A")
    org_b = _make_org(db_session, "B")

    ctx_a = _make_context(org_a.id)
    ctx_b = _make_context(org_b.id)

    branch_a = branches.handle_create_branch(db_session, ctx_a, code="BR-A", name="Branch A")

    # Attempt to deactivate Org A's branch using Org B's context
    with pytest.raises(LookupError):
        branches.handle_deactivate_branch(db_session, ctx_b, branch_id=branch_a.id)


@pytest.mark.db
def test_warehouse_cannot_reference_foreign_branch(iam_kit, db_session) -> None:
    org_a = _make_org(db_session, "WA")
    org_b = _make_org(db_session, "WB")

    ctx_a = _make_context(org_a.id)
    ctx_b = _make_context(org_b.id)

    branch_a = branches.handle_create_branch(db_session, ctx_a, code="BR-WA", name="Branch WA")

    # Attempt to create a warehouse in Org B but assign it to Org A's branch.
    # The application layer catches this via BranchRepository.get_in_org.
    with pytest.raises(LookupError):
        warehouses.handle_create_warehouse(
            db_session, ctx_b, branch_id=branch_a.id, code="WH-CROSS", name="Cross WH"
        )


@pytest.mark.db
def test_composite_fk_prevents_warehouse_branch_org_mismatch(db_session) -> None:
    """Direct database test: bypasses app layer to prove the composite FK works."""
    org_a = _make_org(db_session, "DBA")
    org_b = _make_org(db_session, "DBB")

    branch_a = Branch(
        id=uuid7(), organization_id=org_a.id, code="BR-DBA", name="Branch DBA", status="active"
    )
    db_session.add(branch_a)
    db_session.commit()

    # Attempt to insert a warehouse with org_b but branch_a (which belongs to org_a)
    bad_warehouse = Warehouse(
        id=uuid7(),
        organization_id=org_b.id,  # Mismatch!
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
    """Proves P1.2 residual gap is closed: iam.membership.org_id references org.organization."""
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"fk-test-{uuid7()}@example.com",
        password_hash=hash_password("password"),
        display_name="FK Test",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    # Try to create a membership pointing to a non-existent organization
    from pyrb.modules.iam.infrastructure.models import Membership

    bad_membership = Membership(id=uuid7(), user_id=user.id, org_id=uuid7(), is_active=True)
    db_session.add(bad_membership)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
