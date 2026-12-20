"""Effective-permission resolution and deny-by-default enforcement.

ADR-010 / ADR-019: organization authority.
ADR-020: platform authority is a SEPARATE resolution path.

Organization chain: active user -> active membership -> unrevoked grant ->
active NON-PLATFORM role -> active non-platform permission, all bounded by org_id.

Platform chain: active user -> unrevoked grant -> active PLATFORM role ->
active platform permission. No organization filter and NO membership-active
gate (ADR-024): revoking an organization membership must never disable a
platform administrator. Kill switches are user.is_active, role.is_active and
an explicit platform-authorized grant revocation.

No caching: revocation takes effect on the next request.
"""

from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.permissions import PLATFORM_PREFIX
from pyrb.modules.iam.domain.authorization import (
    AuthorizationContext,
    BranchContext,
    PlatformContext,
    assert_no_escalation,
    assert_platform_capability,
)
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Permission,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.iam.infrastructure.repositories import UserBranchAssignmentRepository

__all__ = [
    "AuthorizationContext",
    "BranchContext",
    "PlatformContext",
    "active_membership",
    "assert_no_escalation",
    "authorize",
    "authorize_branch",
    "authorize_platform",
    "require_active_organization",
    "resolve_branch_permissions",
    "resolve_permissions",
    "resolve_platform_permissions",
]


def active_membership(
    session: SASession, user_id: uuid.UUID, org_id: uuid.UUID
) -> Membership | None:
    stmt = select(Membership).where(
        Membership.user_id == user_id,
        Membership.org_id == org_id,
        Membership.is_active.is_(True),
    )
    return session.execute(stmt).scalar_one_or_none()


def resolve_permissions(
    session: SASession, user_id: uuid.UUID, org_id: uuid.UUID
) -> frozenset[str]:
    """Organization-scoped authority. Platform roles and codes are excluded twice:
    by role flag and by code prefix, so a mis-flagged row still cannot escalate.
    Branch-scoped grants (branch_id IS NOT NULL) never enter the organization
    context: organization authority must not be widened by a branch grant."""
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        return frozenset()

    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(Grant, Grant.role_id == Role.id)
        .join(Membership, Membership.id == Grant.membership_id)
        .where(
            Membership.user_id == user_id,
            Membership.org_id == org_id,
            Membership.is_active.is_(True),
            Grant.org_id == org_id,
            Grant.revoked_at.is_(None),
            Grant.branch_id.is_(None),
            Role.is_active.is_(True),
            Role.is_platform.is_(False),
            Permission.is_active.is_(True),
            ~Permission.code.startswith(PLATFORM_PREFIX),
            or_(Role.org_id.is_(None), Role.org_id == org_id),
        )
        .distinct()
    )
    return frozenset(session.execute(stmt).scalars().all())


def resolve_platform_permissions(session: SASession, user_id: uuid.UUID) -> frozenset[str]:
    """Global authority conferred only by roles explicitly marked is_platform."""
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        return frozenset()

    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(Grant, Grant.role_id == Role.id)
        .join(Membership, Membership.id == Grant.membership_id)
        .where(
            Membership.user_id == user_id,
            # ADR-024 (Batch A2): platform authority is GLOBAL. It is deliberately
            # NOT gated on Membership.is_active, so revoking an organization
            # membership cannot silently disable a platform administrator.
            # The kill switches are user.is_active, role.is_active, and an
            # explicit platform-authorized grant revocation.
            Grant.revoked_at.is_(None),
            # Platform authority is global; branch-scoped grants never confer it.
            Grant.branch_id.is_(None),
            Role.is_active.is_(True),
            Role.is_platform.is_(True),
            Permission.is_active.is_(True),
            Permission.code.startswith(PLATFORM_PREFIX),
        )
        .distinct()
    )
    return frozenset(session.execute(stmt).scalars().all())


def authorize(
    session: SASession, *, user_id: uuid.UUID, org_id: uuid.UUID, permission: str
) -> AuthorizationContext:
    if active_membership(session, user_id, org_id) is None:
        raise MembershipRequiredError()

    permissions = resolve_permissions(session, user_id, org_id)
    context = AuthorizationContext(user_id=user_id, org_id=org_id, permissions=permissions)
    if not context.has(permission):
        raise AuthorizationDeniedError()
    return context


def authorize_platform(
    session: SASession, *, user_id: uuid.UUID, permission: str
) -> PlatformContext:
    context = PlatformContext(
        user_id=user_id, permissions=resolve_platform_permissions(session, user_id)
    )
    assert_platform_capability(context, permission)
    return context


def require_active_organization(session: SASession, org_id: uuid.UUID) -> None:
    """ADR-028: ordinary operational WRITES require an active organization.

    Deliberately exempt: reads, audit access, fiscal closeout, membership /
    role / grant REVOCATION, role deactivation, and all platform operations.
    Takes FOR SHARE on the organization row so a concurrent deactivation
    serializes with the protected write. Lock order: org.organization FIRST,
    before iam.user / iam.membership / iam.role / fiscal rows.
    """
    from pyrb.modules.org import (
        OrganizationInactiveError,
        OrganizationNotFoundError,
        lock_organization_for_share,
    )

    view = lock_organization_for_share(session, org_id)
    if view is None:
        raise OrganizationNotFoundError()
    if view.status != "active":
        raise OrganizationInactiveError()


def resolve_branch_permissions(
    session: SASession, user_id: uuid.UUID, org_id: uuid.UUID, branch_id: uuid.UUID
) -> frozenset[str]:
    """Branch-scoped authority for one user in one branch of one organization.

    Only grants whose branch_id matches the requested branch contribute.
    Organization-scoped grants (branch_id IS NULL) do NOT contribute, so
    org-wide authority never implicitly widens into a branch.
    """
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        return frozenset()

    # Active membership in the organization is required.
    if active_membership(session, user_id, org_id) is None:
        return frozenset()

    # Active assignment to the branch is required.
    assignment = UserBranchAssignmentRepository(session).active_assignment(
        user_id, org_id, branch_id
    )
    if assignment is None:
        return frozenset()

    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(Grant, Grant.role_id == Role.id)
        .join(Membership, Membership.id == Grant.membership_id)
        .where(
            Membership.user_id == user_id,
            Membership.org_id == org_id,
            Membership.is_active.is_(True),
            Grant.org_id == org_id,
            Grant.revoked_at.is_(None),
            Grant.branch_id == branch_id,
            Role.is_active.is_(True),
            Role.is_platform.is_(False),
            Permission.is_active.is_(True),
            ~Permission.code.startswith(PLATFORM_PREFIX),
            or_(Role.org_id.is_(None), Role.org_id == org_id),
        )
        .distinct()
    )
    return frozenset(session.execute(stmt).scalars().all())


def authorize_branch(
    session: SASession,
    *,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    permission: str,
) -> BranchContext:
    """Deny-by-default branch authorization.

    Requires active org membership, active branch assignment, and the specific
    branch-scoped permission. Organization-scoped permissions do not satisfy a
    branch-scoped requirement.
    """
    if active_membership(session, user_id, org_id) is None:
        raise MembershipRequiredError()

    assignment = UserBranchAssignmentRepository(session).active_assignment(
        user_id, org_id, branch_id
    )
    if assignment is None:
        raise AuthorizationDeniedError()

    permissions = resolve_branch_permissions(session, user_id, org_id, branch_id)
    context = BranchContext(
        user_id=user_id, org_id=org_id, branch_id=branch_id, permissions=permissions
    )
    if not context.has(permission):
        raise AuthorizationDeniedError()
    return context
