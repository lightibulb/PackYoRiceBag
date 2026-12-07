"""Role lifecycle and role-permission command handlers.

System roles are read-only. A grantor may only attach permissions they already hold.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

import pyrb.platform.audit.catalogue as _audit_catalogue
import pyrb.platform.audit.context as _audit_context
import pyrb.platform.audit.service as _audit_service
from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    assert_no_escalation,
)
from pyrb.modules.iam.application.permissions import (
    ROLE_PERMISSIONS_ASSIGN,
    ROLE_PERMISSIONS_REVOKE,
    is_platform_code,
)
from pyrb.modules.iam.domain.errors import (
    EscalationDeniedError,
    GrantConflictError,
    PermissionNotFoundError,
    RoleNotFoundError,
    RoleProtectedError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
    RoleRepository,
)
from pyrb.modules.iam.infrastructure.models import Role
from pyrb.platform.audit.catalogue import (
    CATEGORY_ACCESS_CONTROL,
    IAM_ROLE_CREATED,
    IAM_ROLE_PERMISSIONS_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7


def _editable_role(session: SASession, context: AuthorizationContext, role_id: uuid.UUID) -> Role:
    role = RoleRepository(session).get_for_update(role_id)
    if role is None or (role.org_id is not None and role.org_id != context.org_id):
        raise RoleNotFoundError()
    if role.is_system or role.is_platform:
        raise RoleProtectedError()
    return role


def _resolve_permission_ids(
    session: SASession, context: AuthorizationContext, codes: frozenset[str]
) -> list[uuid.UUID]:
    if any(is_platform_code(code) for code in codes):
        raise EscalationDeniedError()
    assert_no_escalation(context, codes)
    found = PermissionRepository(session).by_codes(codes)
    if len(found) != len(codes):
        raise PermissionNotFoundError()
    return [permission.id for permission in found]


def handle_create_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    name: str,
    description: str,
    permission_codes: frozenset[str],
) -> Role:
    permission_ids = _resolve_permission_ids(session, context, permission_codes)
    role = Role(
        id=uuid7(),
        org_id=context.org_id,
        name=name,
        description=description,
        is_system=False,
        is_active=True,
    )
    RoleRepository(session).add(role)
    RoleRepository(session).replace_permissions(role.id, permission_ids)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_CREATED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="role", id=str(role.id)),
            metadata={"name": name},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("A role with that name already exists.") from exc
    return role


def handle_update_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    role_id: uuid.UUID,
    name: str,
    description: str,
) -> Role:
    role = _editable_role(session, context, role_id)
    role.name = name
    role.description = description
    try:
        # Batch D audit coverage
        _audit_service.AuditRecorder(session).record(
            _audit_service.user_action_spec(
                action=_audit_catalogue.IAM_ROLE_UPDATED,
                category=_audit_catalogue.CATEGORY_ACCESS_CONTROL,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=_audit_context.AuditResource(type="role", id=str(role.id)),
                metadata={"name": name},
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("A role with that name already exists.") from exc
    return role


def handle_deactivate_role(
    session: SASession, context: AuthorizationContext, *, role_id: uuid.UUID
) -> Role:
    role = _editable_role(session, context, role_id)
    role.is_active = False
    role.deactivated_at = datetime.now(UTC)
    # Batch D audit coverage
    _audit_service.AuditRecorder(session).record(
        _audit_service.user_action_spec(
            action=_audit_catalogue.IAM_ROLE_DEACTIVATED,
            category=_audit_catalogue.CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_audit_context.AuditResource(type="role", id=str(role.id)),
            severity=_audit_catalogue.SEVERITY_WARNING,
        )
    )
    session.commit()
    return role


def handle_replace_role_permissions(
    session: SASession,
    context: AuthorizationContext,
    *,
    role_id: uuid.UUID,
    permission_codes: frozenset[str],
) -> frozenset[str]:
    """Replace a role permission set with split assign/revoke authority (D-R4).

    Added permissions require iam:roles.permissions.assign; removed permissions
    require iam:roles.permissions.revoke. A mixed change requires both. The check
    is enforced here in the application layer, not only at the route, and runs
    BEFORE any write so an unauthorized mixed change applies nothing.
    """
    role = _editable_role(session, context, role_id)

    current = set(PermissionRepository(session).codes_for_role(role.id))
    requested = set(permission_codes)
    added = requested - current
    removed = current - requested

    required: set[str] = set()
    if added:
        required.add(ROLE_PERMISSIONS_ASSIGN)
    if removed:
        required.add(ROLE_PERMISSIONS_REVOKE)
    if required:
        assert_no_escalation(context, frozenset(required))

    permission_ids = _resolve_permission_ids(session, context, permission_codes)
    RoleRepository(session).replace_permissions(role.id, permission_ids)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_PERMISSIONS_UPDATED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="role", id=str(role.id)),
            metadata={"added": sorted(added), "removed": sorted(removed)},
        )
    )
    session.commit()
    return permission_codes
