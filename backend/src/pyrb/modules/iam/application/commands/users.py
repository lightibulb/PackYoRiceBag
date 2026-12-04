"""User lifecycle command handlers."""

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
from pyrb.modules.iam.infrastructure.models import User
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


def handle_set_user_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    user_id: uuid.UUID,
    active: bool,
) -> User:
    if user_id == context.user_id and not active:
        raise SelfLockoutError()

    user = session.get(User, user_id)
    if user is None:
        raise UserNotFoundError()

    user.is_active = active
    user.deactivated_at = None if active else datetime.now(UTC)
    session.commit()
    return user
