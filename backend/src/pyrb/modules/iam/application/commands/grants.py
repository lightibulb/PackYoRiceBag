"""Membership and role-grant command handlers with audit recording.

AC-02: every command enforces its own capability. ADR-028: GRANTS require an
active organization; REVOCATIONS are exempt (removing access must never be
trapped by deactivation). ADR-021 + P1R-2 8.5: repeated membership revocation
is an idempotent 204 no-op with NO duplicate audit event; a stale unrevoked
organization grant on an inactive membership is still repaired and audited.
P7: only known uniqueness violations map to conflicts.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    assert_no_escalation,
    require_active_organization,
)
from pyrb.modules.iam.application.permissions import (
    MEMBERSHIPS_GRANT,
    MEMBERSHIPS_REVOKE,
    USER_ROLES_GRANT,
    USER_ROLES_REVOKE,
)
from pyrb.modules.iam.domain.errors import (
    AuthorizationDeniedError,
    GrantConflictError,
    MembershipRequiredError,
    PlatformGrantProtectedError,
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
from pyrb.platform.audit.catalogue import (
    CATEGORY_ACCESS_CONTROL,
    IAM_MEMBERSHIP_GRANTED,
    IAM_MEMBERSHIP_REVOKED,
    IAM_ROLE_GRANTED,
    IAM_ROLE_REVOKED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7


def handle_grant_membership(
    session: SASession, context: AuthorizationContext, *, user_id: uuid.UUID
) -> Membership:
    if not context.has(MEMBERSHIPS_GRANT):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    if session.get(User, user_id) is None:
        raise UserNotFoundError()
    memberships = MembershipRepository(session)
    existing = memberships.get_for_update(user_id, context.org_id)
    if existing is not None:
        existing.is_active = True
        AuditRecorder(session).record(
            user_action_spec(
                action=IAM_MEMBERSHIP_GRANTED,
                category=CATEGORY_ACCESS_CONTROL,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="user", id=str(user_id)),
                metadata={"reactivated": True},
            )
        )
        session.commit()
        return existing
    membership = Membership(id=uuid7(), user_id=user_id, org_id=context.org_id, is_active=True)
    memberships.add(membership)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_MEMBERSHIP_GRANTED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="user", id=str(user_id)),
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == "uq_membership_user_org":
            raise GrantConflictError("Membership already exists.") from exc
        raise
    return membership


def handle_revoke_membership(
    session: SASession, context: AuthorizationContext, *, user_id: uuid.UUID
) -> None:
    """Revoke a membership and cascade to its ORGANIZATION grants (ADR-021).

    Idempotent (P1R-2 8.5): already-inactive with no stale organization
    grants is a silent no-op, no audit event. Platform grants are never
    touched (ADR-024). Revocation stays allowed on inactive organizations.
    """
    if not context.has(MEMBERSHIPS_REVOKE):
        raise AuthorizationDeniedError()
    membership = MembershipRepository(session).get_for_update(user_id, context.org_id)
    if membership is None:
        raise MembershipRequiredError()
    grants = GrantRepository(session)
    stale = grants.list_organization_grants(membership.id)
    if not membership.is_active and not stale:
        return
    membership.is_active = False
    now = datetime.now(UTC)
    for grant in stale:
        grants.revoke(grant, now)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_MEMBERSHIP_REVOKED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="user", id=str(user_id)),
        )
    )
    session.commit()


def _target_membership(
    session: SASession, context: AuthorizationContext, user_id: uuid.UUID
) -> Membership:
    membership = MembershipRepository(session).get_for_update(user_id, context.org_id)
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
    if not context.has(USER_ROLES_GRANT):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    membership = _target_membership(session, context, user_id)
    role = RoleRepository(session).get_for_share(role_id)
    if role is None or (role.org_id is not None and role.org_id != context.org_id):
        raise RoleNotFoundError()
    if not role.is_active:
        raise RoleNotFoundError()
    if role.is_platform:
        raise PlatformGrantProtectedError()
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
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_GRANTED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="user", id=str(user_id)),
            metadata={"role_id": str(role_id)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == "uq_grant_active":
            raise GrantConflictError("That role is already granted.") from exc
        raise
    return grant


def handle_revoke_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
) -> None:
    if not context.has(USER_ROLES_REVOKE):
        raise AuthorizationDeniedError()
    # ADR-028 exemption: authority reduction stays available on inactive orgs.
    membership = _target_membership(session, context, user_id)
    target_role = RoleRepository(session).get_for_share(role_id)
    if target_role is not None and target_role.is_platform:
        raise PlatformGrantProtectedError()
    grant = GrantRepository(session).active(membership.id, role_id)
    if grant is None:
        raise GrantConflictError("That role is not currently granted.")
    GrantRepository(session).revoke(grant, datetime.now(UTC))
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_REVOKED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="user", id=str(user_id)),
            metadata={"role_id": str(role_id)},
        )
    )
    session.commit()
