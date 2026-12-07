"""Login and logout command handlers with audit recording.

Audit events are written to the SAME transaction as the operation, so a committed
login/logout always has a committed audit row, and a rollback removes both.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

import pyrb.platform.audit.catalogue as _audit_catalogue
import pyrb.platform.audit.context as _audit_context
import pyrb.platform.audit.redaction as _audit_redaction
import pyrb.platform.audit.service as _audit_service
from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import (
    AccountLockedError,
    AuthenticationError,
)
from pyrb.modules.iam.application.principal import Principal, build_auth_service
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.platform.audit.catalogue import (
    ACTOR_ANONYMOUS,
    AUTH_LOGIN_FAILED,
    AUTH_LOGIN_SUCCEEDED,
    AUTH_LOGOUT,
    CATEGORY_AUTH,
    OUTCOME_FAILED,
    OUTCOME_SUCCESS,
)
from pyrb.platform.audit.context import (
    AuditActor,
    AuditEventSpec,
    AuditRequestContext,
    AuditResource,
)
from pyrb.platform.audit.service import AuditRecorder, user_action_spec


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
    recorder = AuditRecorder(session)
    request_ctx = AuditRequestContext(source="POST /api/v1/auth/login", client_ip=ip_address)

    try:
        sess, csrf_token, user = service.login(login_identity, password, user_agent, ip_address)
    except AuthenticationError as exc:
        # Failed login: anonymous actor, identity recorded for investigation.
        # The password is never included. Commits with the failure counter.
        recorder.record(
            AuditEventSpec(
                action=AUTH_LOGIN_FAILED,
                category=CATEGORY_AUTH,
                outcome=OUTCOME_FAILED,
                actor=AuditActor(type=ACTOR_ANONYMOUS),
                request_context=request_ctx,
                metadata={"login_identity": login_identity},
            )
        )
        # Batch D audit coverage
        if isinstance(exc, AccountLockedError):
            _audit_service.AuditRecorder(session).record(
                _audit_context.AuditEventSpec(
                    action=_audit_catalogue.AUTH_ACCOUNT_LOCKED,
                    category=_audit_catalogue.CATEGORY_AUTH,
                    outcome=_audit_catalogue.OUTCOME_FAILED,
                    actor=_audit_context.AuditActor(type=_audit_catalogue.ACTOR_ANONYMOUS),
                    severity=_audit_catalogue.SEVERITY_WARNING,
                    metadata={"identity_digest": _audit_redaction.identity_digest(login_identity)},
                )
            )
        session.commit()
        raise

    recorder.record(
        AuditEventSpec(
            action=AUTH_LOGIN_SUCCEEDED,
            category=CATEGORY_AUTH,
            outcome=OUTCOME_SUCCESS,
            actor=AuditActor(type="user", user_id=user.id, display=user.display_name),
            request_context=request_ctx,
            resource=AuditResource(type="session", id=str(sess.id)),
        )
    )
    session.commit()
    return (
        sess.id,
        csrf_token,
        Principal(user_id=user.id, display_name=user.display_name, is_active=user.is_active),
    )


def handle_logout(session: SASession, security: SecuritySettings, *, session_id: uuid.UUID) -> None:
    # Attribute the logout to the session's user when resolvable.
    sess_row = session.get(SessionModel, session_id)
    actor_user_id = sess_row.user_id if sess_row is not None else None
    # B2 canonical lock order: iam.user BEFORE iam.session. The audit
    # insert below takes an FK KEY SHARE on this user; taking it now
    # prevents a cycle with platform deactivation.
    if actor_user_id is not None:
        UserRepository(session).get_by_id_for_key_share(actor_user_id)

    build_auth_service(session, security).logout(session_id)

    recorder = AuditRecorder(session)
    if actor_user_id is not None:
        recorder.record(
            user_action_spec(
                action=AUTH_LOGOUT,
                category=CATEGORY_AUTH,
                user_id=actor_user_id,
                resource=AuditResource(type="session", id=str(session_id)),
            )
        )
    else:
        recorder.record(
            AuditEventSpec(
                action=AUTH_LOGOUT,
                category=CATEGORY_AUTH,
                outcome=OUTCOME_SUCCESS,
                actor=AuditActor(type=ACTOR_ANONYMOUS),
                resource=AuditResource(type="session", id=str(session_id)),
            )
        )
    session.commit()
