"""Business-role assignment lifecycle. Membership pattern: one row per
(party, role_code) ever; assign = create-or-reactivate; deactivate = soft
stamp. Idempotent no-ops emit NO audit event. Full transition history is the
audit trail. The party row lock serializes role operations;
uq_party_role_party_code is the database backstop for the create race."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application import rules
from pyrb.modules.mdm.application.errors import (
    PartyInactiveError,
    PartyNotFoundError,
    PartyRoleNotFoundError,
    RoleConflictError,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.repositories import PartyRepository, PartyRoleRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PARTY_ROLE_ASSIGNED,
    MDM_PARTY_ROLE_DEACTIVATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_ROLE_UQ = "uq_party_role_party_code"


def _locked_active_party(
    session: SASession, context: AuthorizationContext, party_id: uuid.UUID
) -> Party:
    party = PartyRepository(session).get_for_update(party_id, context.org_id)
    if party is None:
        raise PartyNotFoundError()
    if party.status != rules.STATUS_ACTIVE:
        raise PartyInactiveError()
    return party


def handle_assign_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    role_code: str,
) -> PartyRole:
    if not context.has(perms.PARTY_ROLES_ASSIGN):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    code = rules.require_role_code(role_code)
    party = _locked_active_party(session, context, party_id)
    repo = PartyRoleRepository(session)
    existing = repo.get_by_code(party.id, code)
    recorder = AuditRecorder(session)
    if existing is not None:
        if existing.is_active:
            return existing  # idempotent no-op, no audit
        existing.is_active = True
        existing.reactivated_at = datetime.now(UTC)
        existing.reactivated_by_id = context.user_id
        recorder.record(
            user_action_spec(
                action=MDM_PARTY_ROLE_ASSIGNED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="party", id=str(party.id)),
                metadata={
                    "role_code": code,
                    "assignment_id": str(existing.id),
                    "reactivated": True,
                },
            )
        )
        session.commit()
        return existing
    assignment = PartyRole(
        id=uuid7(),
        organization_id=context.org_id,
        party_id=party.id,
        role_code=code,
        is_active=True,
        assigned_by_id=context.user_id,
    )
    repo.add(assignment)
    recorder.record(
        user_action_spec(
            action=MDM_PARTY_ROLE_ASSIGNED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="party", id=str(party.id)),
            metadata={
                "role_code": code,
                "assignment_id": str(assignment.id),
                "reactivated": False,
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _ROLE_UQ:
            raise RoleConflictError() from exc
        raise
    return assignment


def handle_deactivate_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> PartyRole:
    if not context.has(perms.PARTY_ROLES_REVOKE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    repo = PartyRoleRepository(session)
    if repo.get_in_party(assignment_id, party.id, context.org_id) is None:
        raise PartyRoleNotFoundError()
    assignment = repo.get_for_update(assignment_id)
    if assignment is None:
        raise PartyRoleNotFoundError()
    if not assignment.is_active:
        return assignment  # idempotent no-op, no audit
    assignment.is_active = False
    assignment.deactivated_at = datetime.now(UTC)
    assignment.deactivated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_ROLE_DEACTIVATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="party", id=str(party.id)),
            metadata={
                "role_code": assignment.role_code,
                "assignment_id": str(assignment.id),
            },
        )
    )
    session.commit()
    return assignment
