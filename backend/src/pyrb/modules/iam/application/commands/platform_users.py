"""Platform-level global account lifecycle with audit recording (ADR-020)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.permissions import (
    PLATFORM_USERS_ACTIVATE,
    PLATFORM_USERS_DEACTIVATE,
)
from pyrb.modules.iam.domain.authorization import PlatformContext, assert_platform_capability
from pyrb.modules.iam.domain.errors import SelfLockoutError, UserNotFoundError
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository, UserRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_ACCESS_CONTROL,
    IAM_USER_ACTIVATED,
    IAM_USER_DEACTIVATED,
    SEVERITY_CRITICAL,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec


def handle_platform_set_user_active(
    session: SASession,
    context: PlatformContext,
    *,
    user_id: uuid.UUID,
    active: bool,
) -> User:
    if user_id == context.user_id and not active:
        raise SelfLockoutError()

    required = PLATFORM_USERS_ACTIVATE if active else PLATFORM_USERS_DEACTIVATE
    assert_platform_capability(context, required)

    user = UserRepository(session).get_by_id_for_update(user_id)
    if user is None:
        raise UserNotFoundError()

    now = datetime.now(UTC)
    user.is_active = active
    user.deactivated_at = None if active else now

    if not active:
        SessionRepository(session).revoke_all_for_user(user_id, now)

    action = IAM_USER_ACTIVATED if active else IAM_USER_DEACTIVATED
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            resource=AuditResource(type="user", id=str(user_id)),
            severity=SEVERITY_CRITICAL,
        )
    )
    session.commit()
    return user
