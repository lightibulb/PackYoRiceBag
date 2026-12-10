"""Platform grant lifecycle (ADR-024) with continuity protection (ADR-027).

Self-revocation of platform authority is categorically refused. The last
effective platform administrator can never be removed by ordinary
operations. All authority-reducing paths serialize on the platform advisory
lock BEFORE any row lock, so two concurrent revocations can never both pass
a stale count. Authorization stays request-time (PlatformContext pattern);
the under-lock continuity check is the concurrency guarantee.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import NoReturn

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.permissions import PLATFORM_ROLES_REVOKE
from pyrb.modules.iam.application.platform_continuity import (
    effective_platform_admin_ids,
    lock_platform_authority,
)
from pyrb.modules.iam.domain.authorization import PlatformContext, assert_platform_capability
from pyrb.modules.iam.domain.errors import (
    GrantConflictError,
    PlatformContinuityError,
    PlatformRevokeReasonRequiredError,
    PlatformSelfRevocationError,
    RoleNotFoundError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    GrantRepository,
    RoleRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_ACCESS_CONTROL,
    IAM_PLATFORM_ROLE_REVOKE_DENIED,
    IAM_PLATFORM_ROLE_REVOKED,
    OUTCOME_DENIED,
    SEVERITY_CRITICAL,
    SEVERITY_WARNING,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import AppError


def _deny(
    session: SASession,
    context: PlatformContext,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    reason_code: str,
    error: AppError,
) -> NoReturn:
    """Discard partial work, durably audit the denial, then raise."""
    session.rollback()
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_PLATFORM_ROLE_REVOKE_DENIED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            outcome=OUTCOME_DENIED,
            severity=SEVERITY_WARNING,
            resource=AuditResource(type="user", id=str(user_id)),
            metadata={"role_id": str(role_id), "reason_code": reason_code},
        )
    )
    session.commit()
    raise error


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

    # ADR-027: advisory lock FIRST, before any row lock.
    lock_platform_authority(session)

    if user_id == context.user_id:
        _deny(session, context, user_id, role_id, "self_revocation", PlatformSelfRevocationError())

    grants = GrantRepository(session)
    grant_ids = grants.active_platform_grant_ids(user_id, role_id)
    if not grant_ids:
        raise GrantConflictError("That platform role is not currently granted.")

    target_was_admin = user_id in effective_platform_admin_ids(session)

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

    if target_was_admin:
        # Flush so the count sees THIS transaction's revocations.
        session.flush()
        if not effective_platform_admin_ids(session):
            _deny(
                session, context, user_id, role_id, "last_administrator", PlatformContinuityError()
            )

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
