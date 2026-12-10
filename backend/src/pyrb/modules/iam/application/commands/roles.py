"""Role lifecycle and role-permission command handlers.

System roles are read-only. P1R-2 P1 / R4: creating a role with ANY initial
permission requires ROLE_PERMISSIONS_ASSIGN separately from ROLES_CREATE;
an empty role requires only ROLES_CREATE. Every command enforces its own
capability (AC-02); the route guard is defense in depth. Ordinary writes
require an active organization (ADR-028); role DEACTIVATION is exempt
because it reduces authority. Only the known role-name uniqueness indexes
map to a conflict; any other integrity failure stays observable (P7).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import NoReturn

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    assert_no_escalation,
    require_active_organization,
)
from pyrb.modules.iam.application.permissions import (
    ROLE_PERMISSIONS_ASSIGN,
    ROLE_PERMISSIONS_REVOKE,
    ROLES_CREATE,
    ROLES_DEACTIVATE,
    ROLES_UPDATE,
    is_platform_code,
)
from pyrb.modules.iam.domain.errors import (
    AuthorizationDeniedError,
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
    IAM_ROLE_DEACTIVATED,
    IAM_ROLE_PERMISSIONS_UPDATED,
    IAM_ROLE_UPDATED,
    SEVERITY_WARNING,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_ROLE_NAME_UQ = frozenset({"uq_role_org_name", "uq_role_system_name"})


def _raise_for_role_integrity(exc: IntegrityError) -> NoReturn:
    """P7: only the known role-name uniqueness indexes map to a conflict."""
    if integrity_constraint_name(exc) in _ROLE_NAME_UQ:
        raise GrantConflictError("A role with that name already exists.") from exc
    raise exc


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
    if not context.has(ROLES_CREATE):
        raise AuthorizationDeniedError()
    if permission_codes:
        assert_no_escalation(context, frozenset({ROLE_PERMISSIONS_ASSIGN}))
    require_active_organization(session, context.org_id)
    permission_ids = _resolve_permission_ids(session, context, permission_codes)
    role = Role(
        id=uuid7(),
        org_id=context.org_id,
        name=name,
        description=description,
        is_system=False,
        is_active=True,
    )
    # replace_permissions() flushes internally, so the role INSERT can be
    # emitted BEFORE the final commit. The integrity-translation boundary
    # must cover EVERY emission point, not just commit (P15-18 defect class).
    try:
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
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_role_integrity(exc)
    return role


def handle_update_role(
    session: SASession,
    context: AuthorizationContext,
    *,
    role_id: uuid.UUID,
    name: str,
    description: str,
) -> Role:
    if not context.has(ROLES_UPDATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    role = _editable_role(session, context, role_id)
    role.name = name
    role.description = description
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_UPDATED,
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
        _raise_for_role_integrity(exc)
    return role


def handle_deactivate_role(
    session: SASession, context: AuthorizationContext, *, role_id: uuid.UUID
) -> Role:
    if not context.has(ROLES_DEACTIVATE):
        raise AuthorizationDeniedError()
    # ADR-028 exemption: deactivation reduces authority; allowed on inactive orgs.
    role = _editable_role(session, context, role_id)
    role.is_active = False
    role.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_ROLE_DEACTIVATED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="role", id=str(role.id)),
            severity=SEVERITY_WARNING,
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

    The diff is computed UNDER the role lock (B4). A no-op change requires
    no capability (existing contract, preserved).
    """
    require_active_organization(session, context.org_id)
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
