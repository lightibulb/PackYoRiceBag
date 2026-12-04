"""Platform-level global account lifecycle (ADR-020, audit finding R1 rework).

Enforcement layer: APPLICATION. The command re-checks the platform capability even
though the route already did, so any future caller inherits the boundary.

There is deliberately NO organization membership check: platform authority is global.
iam.session carries no org_id, so revoking every session of the account inherently
invalidates access across ALL organizations in the same transaction.

Lock order matches AuthService.login: iam.user BEFORE iam.session.
"""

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

    session.commit()
    return user
