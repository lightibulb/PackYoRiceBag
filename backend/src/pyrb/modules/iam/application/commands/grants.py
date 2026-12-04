"""Membership and role-grant command handlers.

Revocation is soft, preserving authorization history. Cross-org grants are rejected by
the composite foreign key and the role-scope trigger in migration 0003.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    assert_no_escalation,
)
from pyrb.modules.iam.domain.errors import (
    GrantConflictError,
    MembershipRequiredError,
    RoleNotFoundError,
    UserNotFoundError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    GrantRepository,
    MembershipRepository,
    PermissionRepository,
    RoleRepository,
)
from pyrb.modules.iam.infrastructure.models import Grant, Membership, User
from pyrb.platform.ids import uuid7


def handle_grant_membership(
    session: SASession, context: AuthorizationContext, *, user_id: uuid.UUID
) -> Membership:
    if session.get(User, user_id) is None:
        raise UserNotFoundError()

    memberships = MembershipRepository(session)
    existing = memberships.get(user_id, context.org_id)
    if existing is not None:
        existing.is_active = True
        session.commit()
        return existing

    membership = Membership(id=uuid7(), user_id=user_id, org_id=context.org_id, is_active=True)
    memberships.add(membership)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Membership already exists.") from exc
    return membership


def handle_revoke_membership(
    session: SASession, context: AuthorizationContext, *, user_id: uuid.UUID
) -> None:
    """Revoke a membership and cascade to its grants (ADR-021 / D-R5).

    Revocation is soft. Grant rows are retained with revoked_at set, preserving
    history. Reactivating the membership later restores the membership ONLY; it
    does not resurrect these grants. Fresh role assignment must be re-authorized.
    """
    membership = MembershipRepository(session).get(user_id, context.org_id)
    if membership is None:
        raise MembershipRequiredError()
    membership.is_active = False

    now = datetime.now(UTC)
    grants = GrantRepository(session)
    for grant in grants.list_for_membership(membership.id):
        grants.revoke(grant, now)

    session.commit()


def _target_membership(
    session: SASession, context: AuthorizationContext, user_id: uuid.UUID
) -> Membership:
    membership = MembershipRepository(session).get(user_id, context.org_id)
    if membership is None or not membership.is_active:
        raise MembershipRequiredError()
    return membership


def handle_grant_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
) -> Grant:
    membership = _target_membership(session, context, user_id)

    role = RoleRepository(session).get(role_id)
    if role is None or (role.org_id is not None and role.org_id != context.org_id):
        raise RoleNotFoundError()
    if not role.is_active:
        raise RoleNotFoundError()

    assert_no_escalation(context, PermissionRepository(session).codes_for_role(role.id))

    grants = GrantRepository(session)
    if grants.active(membership.id, role.id) is not None:
        raise GrantConflictError("That role is already granted.")

    grant = Grant(
        id=uuid7(),
        org_id=context.org_id,
        membership_id=membership.id,
        role_id=role.id,
        granted_by_id=context.user_id,
    )
    grants.add(grant)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("That role is already granted.") from exc
    return grant


def handle_revoke_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
) -> None:
    membership = _target_membership(session, context, user_id)
    grant = GrantRepository(session).active(membership.id, role_id)
    if grant is None:
        raise GrantConflictError("That role is not currently granted.")
    GrantRepository(session).revoke(grant, datetime.now(UTC))
    session.commit()
