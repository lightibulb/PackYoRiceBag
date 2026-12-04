"""IAM dependencies: authentication, rate limiting, and permission enforcement.

The API layer imports application services only, never infrastructure (P0.2 D6).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Cookie, Depends, Header, Query, Request
from sqlalchemy.orm import Session as SASession

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import AuthService, SessionExpiredError
from pyrb.modules.iam.application.authorization import AuthorizationContext, authorize
from pyrb.modules.iam.application.commands.session import handle_validate_session
from pyrb.modules.iam.application.principal import Principal, build_auth_service
from pyrb.modules.iam.application.rate_limit import RateLimitExceededError
from pyrb.platform.db import session_dependency

SESSION_COOKIE_NAME = "pyrb_session"
CSRF_HEADER_NAME = "x-csrf-token"


def get_auth_service(
    session: Annotated[SASession, Depends(session_dependency)],
    request: Request,
) -> AuthService:
    security: SecuritySettings = request.app.state.settings.security
    return build_auth_service(session, security)


def require_login_rate_limit(request: Request) -> None:
    """Reject the request when the per-client login token bucket is empty."""
    limiter = request.app.state.login_rate_limiter
    client_ip = request.client.host if request.client else "unknown"
    if not limiter.consume(client_ip):
        raise RateLimitExceededError()


def require_authenticated(
    request: Request,
    session: Annotated[SASession, Depends(session_dependency)],
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
    x_csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> Principal:
    if session_id is None:
        raise SessionExpiredError()

    try:
        session_uuid = uuid.UUID(session_id)
    except ValueError:
        raise SessionExpiredError() from None

    return handle_validate_session(
        session,
        request.app.state.settings.security,
        session_id=session_uuid,
        csrf_token=x_csrf_token,
        is_state_changing=request.method not in ("GET", "HEAD", "OPTIONS"),
    )


def require_permission(permission: str) -> Callable[..., AuthorizationContext]:
    """Enforce one permission in a validated organization context.

    org_id is client-supplied but never trusted: membership and grants are verified
    server-side, so an unknown or foreign organization yields no authority.
    """

    def dependency(
        session: Annotated[SASession, Depends(session_dependency)],
        principal: Annotated[Principal, Depends(require_authenticated)],
        org_id: Annotated[uuid.UUID, Query(alias="org_id")],
    ) -> AuthorizationContext:
        return authorize(
            session,
            user_id=principal.user_id,
            org_id=org_id,
            permission=permission,
        )

    return dependency
