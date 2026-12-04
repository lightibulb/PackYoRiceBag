"""User lifecycle command handlers.

Organization boundary (R1): iam.user is a GLOBAL record; organization membership is
expressed by iam.membership. An organization-scoped administrator may therefore only
administer a user who has a membership row in the actor's organization. A target with
no such relationship is reported as not found, which also avoids leaking existence.

Session lifecycle (R2): deactivating an account revokes every outstanding session in
the SAME transaction, so reactivation cannot resurrect a previously issued session.

Known residual (decision D-A): because the user record is global, deactivation also
removes access in any OTHER organization the target belongs to. This is recorded in
OPEN-ISSUES and requires an owner policy decision.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import (
    GrantConflictError,
    SelfLockoutError,
    UserNotFoundError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import MembershipRepository
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository, UserRepository
from pyrb.platform.ids import uuid7


def handle_create_user(
    session: SASession,
    context: AuthorizationContext,
    *,
    login_identity: str,
    password: str,
    display_name: str,
) -> User:
    """Create a global user record. Organization membership is granted separately."""
    user = User(
        id=uuid7(),
        login_identity=login_identity,
        password_hash=hash_password(password),
        display_name=display_name,
        is_active=True,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Login identity already exists.") from exc
    return user


def _target_user_in_organization(
    session: SASession, context: AuthorizationContext, user_id: uuid.UUID
) -> User:
    """Lock the target and prove the organization relationship before any mutation.

    Membership existence is required regardless of its active flag: account status
    is a global property, distinct from membership status, so an administrator must
    still be able to reactivate an account whose membership is currently inactive.
    """
    user = UserRepository(session).get_by_id_for_update(user_id)
    if user is None:
        raise UserNotFoundError()
    if MembershipRepository(session).get(user_id, context.org_id) is None:
        raise UserNotFoundError()
    return user


def handle_set_user_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    user_id: uuid.UUID,
    active: bool,
) -> User:
    if user_id == context.user_id and not active:
        raise SelfLockoutError()

    user = _target_user_in_organization(session, context, user_id)
    now = datetime.now(UTC)

    user.is_active = active
    user.deactivated_at = None if active else now

    if not active:
        SessionRepository(session).revoke_all_for_user(user_id, now)

    session.commit()
    return user
