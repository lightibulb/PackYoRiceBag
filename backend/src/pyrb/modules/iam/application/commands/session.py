"""Session validation command handler (P11C-07).

A read-only request never reaches a business command handler, so expiry-driven
revocation would otherwise be rolled back when the request session closes. This
handler owns exactly that write.

Successful state-changing validation deliberately does NOT commit here: the route's
command handler owns that transaction and commits the sliding-expiry update with it
(P0.1 rule 22).
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import SessionExpiredError
from pyrb.modules.iam.application.principal import Principal, build_auth_service


def handle_validate_session(
    session: SASession,
    security: SecuritySettings,
    *,
    session_id: uuid.UUID,
    csrf_token: str | None,
    is_state_changing: bool,
) -> Principal:
    service = build_auth_service(session, security)
    try:
        user, _ = service.validate_session(session_id, csrf_token, is_state_changing)
    except SessionExpiredError:
        # Persist the expiry-driven revocation; no business command will run.
        session.commit()
        raise

    return Principal(
        user_id=user.id,
        display_name=user.display_name,
        is_active=user.is_active,
    )
