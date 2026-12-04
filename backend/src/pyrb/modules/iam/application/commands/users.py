"""Organization-scoped user commands.

ADR-020 (owner directive): an organization administrator may NOT activate or
deactivate a global iam.user record. Global account lifecycle lives in
commands/platform_users.py and requires a platform capability. Organization
administrators remove access by revoking MEMBERSHIP (commands/grants.py), which
cascades to grants per ADR-021.

Residual, declared: handle_create_user still creates a global user record under an
organization-scoped capability. A created user holds no authority until a membership
and grants exist. Whether creation should also be platform-only is an open decision.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import GrantConflictError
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
