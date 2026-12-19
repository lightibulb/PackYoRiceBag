"""Organization-scoped user commands with audit recording (ADR-020)."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    require_active_organization,
)
from pyrb.modules.iam.application.password_policy import (
    validate_login_identity,
    validate_password,
)
from pyrb.modules.iam.application.permissions import USERS_CREATE
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, GrantConflictError
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.audit.catalogue import CATEGORY_ACCESS_CONTROL, IAM_USER_CREATED
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7


def handle_create_user(
    session: SASession,
    context: AuthorizationContext,
    *,
    login_identity: str,
    password: str,
    display_name: str,
) -> User:
    if not context.has(USERS_CREATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    validate_login_identity(login_identity)
    validate_password(password)
    user = User(
        id=uuid7(),
        login_identity=login_identity,
        password_hash=hash_password(password),
        display_name=display_name,
        is_active=True,
    )
    session.add(user)
    AuditRecorder(session).record(
        user_action_spec(
            action=IAM_USER_CREATED,
            category=CATEGORY_ACCESS_CONTROL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="user", id=str(user.id)),
            metadata=None,
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == "uq_user_login_identity":
            raise GrantConflictError("Login identity already exists.") from exc
        raise
    return user
