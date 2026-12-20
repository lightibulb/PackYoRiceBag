"""D12 B2: branch membership, assignment, and server-validated branch context.

Real PostgreSQL. Marker db. Covers the assignment table, the branch-scoped
permission resolver, and deny-by-default branch authorization. Cross-branch
isolation and escalation tests live in the B5 suite.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import (
    authorize_branch,
    resolve_branch_permissions,
)
from pyrb.modules.iam.domain.authorization import BranchContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.models import UserBranchAssignment
from pyrb.modules.iam.infrastructure.repositories import UserBranchAssignmentRepository
from pyrb.platform.ids import uuid7

BRANCH_READ = config_perms.BRANCH_CONFIG_READ


def _actor(iam_kit, org_id):
    user = iam_kit.user()
    membership = iam_kit.membership(user, org_id)
    return user, membership


def _branch_role_grant(iam_kit, membership, org_id, branch_id, codes=(BRANCH_READ,)):
    role = iam_kit.role(org_id, codes=codes)
    return iam_kit.grant(membership, role, org_id, branch_id=branch_id)


@pytest.mark.db
def test_branch_permission_requires_explicit_assignment(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_organization_scoped_grant_does_not_satisfy_branch_permission(
    db_session, iam_kit, iam_org_id
) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    # Same permission code, but granted at organization scope (branch_id NULL).
    iam_kit.grant(membership, iam_kit.role(iam_org_id, codes=(BRANCH_READ,)), iam_org_id)

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_branch_scoped_grant_resolves_only_for_assigned_branch(
    db_session, iam_kit, iam_org_id
) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch_a)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch_a.id)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch_b.id)

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch_a.id) == frozenset(
        {BRANCH_READ}
    )
    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch_b.id) == frozenset()


@pytest.mark.db
def test_authorize_branch_returns_verified_context(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)

    context = authorize_branch(
        db_session,
        user_id=user.id,
        org_id=iam_org_id,
        branch_id=branch.id,
        permission=BRANCH_READ,
    )
    assert isinstance(context, BranchContext)
    assert context.user_id == user.id
    assert context.org_id == iam_org_id
    assert context.branch_id == branch.id
    assert context.has(BRANCH_READ)


@pytest.mark.db
def test_revoked_assignment_denies_immediately(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    assignment = iam_kit.assign_branch(user.id, branch)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)
    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id)

    repo = UserBranchAssignmentRepository(db_session)
    now = datetime.now(UTC)
    repo.revoke(user.id, iam_org_id, branch.id, now)
    db_session.commit()

    assert assignment.is_active is False
    assert assignment.revoked_at == now
    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_revoked_branch_grant_denies(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    grant = _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)

    grant.revoked_at = datetime.now(UTC)
    db_session.commit()

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_inactive_membership_blocks_branch_authority(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)

    membership.is_active = False
    db_session.commit()

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(MembershipRequiredError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_inactive_user_has_no_branch_authority(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    _branch_role_grant(iam_kit, membership, iam_org_id, branch.id)

    user.is_active = False
    db_session.commit()

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        authorize_branch(
            db_session,
            user_id=user.id,
            org_id=iam_org_id,
            branch_id=branch.id,
            permission=BRANCH_READ,
        )


@pytest.mark.db
def test_platform_code_never_resolves_through_branch(db_session, iam_kit, iam_org_id) -> None:
    user, membership = _actor(iam_kit, iam_org_id)
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    _branch_role_grant(
        iam_kit,
        membership,
        iam_org_id,
        branch.id,
        codes=(catalogue.PLATFORM_USERS_DEACTIVATE,),
    )

    assert resolve_branch_permissions(db_session, user.id, iam_org_id, branch.id) == frozenset()


@pytest.mark.db
def test_assignment_branch_must_belong_to_organization(db_session, iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    other_org = iam_kit.org()
    foreign_branch = iam_kit.branch(other_org.id)

    db_session.add(
        UserBranchAssignment(
            id=uuid7(),
            user_id=user.id,
            branch_id=foreign_branch.id,
            org_id=iam_org_id,
            is_active=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.db
def test_duplicate_active_assignment_rejected(db_session, iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    branch = iam_kit.branch(iam_org_id)
    iam_kit.assign_branch(user.id, branch)

    db_session.add(
        UserBranchAssignment(
            id=uuid7(),
            user_id=user.id,
            branch_id=branch.id,
            org_id=iam_org_id,
            is_active=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.db
def test_revoke_is_idempotent_and_reassignment_allowed(db_session, iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    branch = iam_kit.branch(iam_org_id)
    first = iam_kit.assign_branch(user.id, branch)
    repo = UserBranchAssignmentRepository(db_session)
    now = datetime.now(UTC)

    repo.revoke(user.id, iam_org_id, branch.id, now)
    db_session.commit()
    repo.revoke(user.id, iam_org_id, branch.id, now)
    db_session.commit()
    assert first.revoked_at == now

    second = iam_kit.assign_branch(user.id, branch)
    assert second.id != first.id
    assert repo.active_assignment(user.id, iam_org_id, branch.id) == second
    assert [a.id for a in repo.active_assignments_for_user(user.id)] == [second.id]
