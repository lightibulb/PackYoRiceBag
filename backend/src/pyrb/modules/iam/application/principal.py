"""Authenticated principal DTO. Keeps ORM models out of the API layer (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session as SASession

from pyrb.config import SecuritySettings
from pyrb.modules.iam.application.auth_service import AuthService


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    display_name: str
    is_active: bool


def build_auth_service(session: SASession, security: SecuritySettings) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(minutes=security.session_idle_timeout_minutes),
        absolute_timeout=timedelta(days=security.session_absolute_timeout_days),
        max_failed_attempts=security.lockout_max_failed_attempts,
        lockout_duration=timedelta(minutes=security.lockout_duration_minutes),
    )


def authenticate(
    session: SASession,
    security: SecuritySettings,
    *,
    session_id: uuid.UUID,
    csrf_token: str | None,
    is_state_changing: bool,
) -> Principal:
    service = build_auth_service(session, security)
    user, _ = service.validate_session(session_id, csrf_token, is_state_changing)
    return Principal(user_id=user.id, display_name=user.display_name, is_active=user.is_active)
