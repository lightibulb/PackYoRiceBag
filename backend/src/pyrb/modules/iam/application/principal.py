"""Authenticated principal DTO and auth-service construction (P0.2 D4/D6).

Session validation itself lives in application/commands/session.py because it may
own a transaction (P11C-07). This module stays write-free.
"""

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
