"""Login and logout command handlers. Moves the P1.1c route-owned commits here."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import AuthenticationError
from pyrb.modules.iam.application.principal import Principal, build_auth_service


def handle_login(
    session: SASession,
    security: SecuritySettings,
    *,
    login_identity: str,
    password: str,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[uuid.UUID, str, Principal]:
    service = build_auth_service(session, security)
    try:
        sess, csrf_token, user = service.login(login_identity, password, user_agent, ip_address)
    except AuthenticationError:
        # Persist the failure counter and any lockout before propagating.
        session.commit()
        raise
    session.commit()
    return (
        sess.id,
        csrf_token,
        Principal(user_id=user.id, display_name=user.display_name, is_active=user.is_active),
    )


def handle_logout(session: SASession, security: SecuritySettings, *, session_id: uuid.UUID) -> None:
    build_auth_service(session, security).logout(session_id)
    session.commit()
