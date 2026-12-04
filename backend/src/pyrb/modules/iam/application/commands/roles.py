"""Role lifecycle and role-permission command handlers.

System roles are read-only. A grantor may only attach permissions they already hold.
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
    PermissionNotFoundError,
    RoleNotFoundError,
    RoleProtectedError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
    RoleRepository,
)
from pyrb.modules.iam.infrastructure.models import Role
from pyrb.platform.ids import uuid7


def _editable_role(session: SASession, context: AuthorizationContext, role_id: uuid.UUID) -> Role:
    role = RoleRepository(session).get(role_id)
    if role is None or (role.org_id is not None and role.org_id != context.org_id):
        raise RoleNotFoundError()
    if role.is_system:
        raise RoleProtectedError()
    return role


def _resolve_permission_ids(
    session: SASession, context: AuthorizationContext, codes: frozenset[str]
) -> list[uuid.UUID]:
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
    session.commit()
    return role


def handle_replace_role_permissions(
    session: SASession,
    context: AuthorizationContext,
    *,
    role_id: uuid.UUID,
    permission_codes: frozenset[str],
) -> frozenset[str]:
    role = _editable_role(session, context, role_id)
    permission_ids = _resolve_permission_ids(session, context, permission_codes)
    RoleRepository(session).replace_permissions(role.id, permission_ids)
    session.commit()
    return permission_codes
