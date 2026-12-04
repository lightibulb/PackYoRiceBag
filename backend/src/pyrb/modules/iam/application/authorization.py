"""Effective-permission resolution and deny-by-default enforcement (ADR-010, ADR-019).

Chain: active user -> active membership -> unrevoked grant -> active role -> active
permission. Any broken link yields no permission. No caching: revocation is immediate.
The pure policy lives in domain/authorization.py and is re-exported here.
"""

from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.domain.authorization import AuthorizationContext, assert_no_escalation
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Permission,
    Role,
    RolePermission,
    User,
)

__all__ = [
    "AuthorizationContext",
    "active_membership",
    "assert_no_escalation",
    "authorize",
    "resolve_permissions",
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
    """Return the actor's effective permission codes in one organization."""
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
            Role.is_active.is_(True),
            Permission.is_active.is_(True),
            or_(Role.org_id.is_(None), Role.org_id == org_id),
        )
        .distinct()
    )
    return frozenset(session.execute(stmt).scalars().all())


def authorize(
    session: SASession, *, user_id: uuid.UUID, org_id: uuid.UUID, permission: str
) -> AuthorizationContext:
    """Verify membership and the required permission, or raise. Deny by default."""
    if active_membership(session, user_id, org_id) is None:
        raise MembershipRequiredError()

    permissions = resolve_permissions(session, user_id, org_id)
    context = AuthorizationContext(user_id=user_id, org_id=org_id, permissions=permissions)
    if not context.has(permission):
        raise AuthorizationDeniedError()
    return context
