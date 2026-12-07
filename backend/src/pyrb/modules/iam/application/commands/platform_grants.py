"""Platform grant lifecycle (Batch A2, decision D1(b)).

Platform authority is global. It is created only by the audited bootstrap CLI and
revoked only here, under a platform capability. Organization-scoped commands are
structurally forbidden from touching it.

Locking follows ADR-009: discover ids with a joined NON-locking read, then lock each
grant by single-table key in sorted order, re-checking the predicate after the lock.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.permissions import PLATFORM_ROLES_REVOKE
from pyrb.modules.iam.domain.authorization import PlatformContext, assert_platform_capability
from pyrb.modules.iam.domain.errors import (
    GrantConflictError,
    PlatformRevokeReasonRequiredError,
    RoleNotFoundError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    GrantRepository,
    RoleRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_ACCESS_CONTROL,
    IAM_PLATFORM_ROLE_REVOKED,
    SEVERITY_CRITICAL,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec


def handle_revoke_platform_role(
    session: SASession,
    context: PlatformContext,
    *,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    reason: str,
) -> int:
    cleaned = reason.strip()
    if not cleaned:
        raise PlatformRevokeReasonRequiredError()

    assert_platform_capability(context, PLATFORM_ROLES_REVOKE)

    role = RoleRepository(session).get(role_id)
    if role is None or not role.is_platform:
        raise RoleNotFoundError()

    grants = GrantRepository(session)
    grant_ids = grants.active_platform_grant_ids(user_id, role_id)
    if not grant_ids:
        raise GrantConflictError("That platform role is not currently granted.")

    revoked = 0
    now = datetime.now(UTC)
    for grant_id in grant_ids:
        grant = grants.get_for_update(grant_id)
        if grant is None or grant.revoked_at is not None:
            continue
        grants.revoke(grant, now)
        revoked += 1

    if revoked == 0:
        raise GrantConflictError("That platform role is not currently granted.")

    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_PLATFORM_ROLE_REVOKED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            resource=AuditResource(type="user", id=str(user_id)),
            severity=SEVERITY_CRITICAL,
            metadata={
                "role_id": str(role_id),
                "grants_revoked": revoked,
                "reason": cleaned,
            },
        )
    )
    session.commit()
    return revoked
