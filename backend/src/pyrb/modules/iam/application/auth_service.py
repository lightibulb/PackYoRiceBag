"""Authentication service (P1.1c, ADR-010).

Server-side sessions with Argon2id verification, CSRF issuance, idle and absolute
expiry, immediate revocation, failed-login lockout, and timing-equalized responses.
Authorization (roles/permissions) is P1.2.

The service never commits; the calling command handler owns the transaction
(P0.1 rule 22). Timeouts and lockout thresholds are injected so tests can isolate
configuration.
"""

from __future__ import annotations

import contextlib
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository, UserRepository
from pyrb.platform.errors import AppError
from pyrb.platform.ids import uuid7


class AuthenticationError(AppError):
    status_code = 401
    code = "iam.authentication_failed"
    title = "Authentication Failed"
    safe_detail = "Invalid credentials or inactive account."


class SessionExpiredError(AppError):
    status_code = 401
    code = "iam.session_expired"
    title = "Session Expired"
    safe_detail = "The session has expired or been revoked."


class CsrfError(AppError):
    status_code = 403
    code = "iam.csrf_invalid"
    title = "Invalid CSRF Token"
    safe_detail = "The CSRF token is missing or invalid."


hasher = PasswordHasher()


# Precomputed hash used to equalize response timing when the login identity is
# unknown, so account existence cannot be inferred from latency.
@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """Computed once on first use, not at import time."""
    return hasher.hash("pyrb-timing-equalization-dummy")


def hash_password(password: str) -> str:
    """Hash a password with Argon2id. Never log the input or the output."""
    return hasher.hash(password)


def _hash_csrf(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generate_csrf_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, _hash_csrf(token)


class AuthService:
    def __init__(
        self,
        session: SASession,
        *,
        idle_timeout: timedelta,
        absolute_timeout: timedelta,
        max_failed_attempts: int,
        lockout_duration: timedelta,
    ) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._sessions = SessionRepository(session)
        self._idle_timeout = idle_timeout
        self._absolute_timeout = absolute_timeout
        self._max_failed_attempts = max_failed_attempts
        self._lockout_duration = lockout_duration

    def login(
        self,
        login_identity: str,
        password: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[SessionModel, str, User]:
        now = datetime.now(UTC)
        user = self._users.get_by_login_identity(login_identity)

        if user is None:
            # Equalize timing so account existence cannot be inferred.
            self._verify_against_dummy(password)
            raise AuthenticationError()

        # Clear an expired lock so the account gets a fresh attempt window.
        if user.locked_until is not None and now >= user.locked_until:
            user.failed_login_count = 0
            user.locked_until = None

        # Always run Argon2 for existing users to keep timing uniform.
        password_ok = self._verify_password(user, password)

        # A locked account is rejected even with the correct password.
        if user.locked_until is not None and now < user.locked_until:
            raise AuthenticationError()

        if not password_ok:
            self._record_failed_login(user, now)
            raise AuthenticationError()

        if not user.is_active:
            raise AuthenticationError()

        # Successful login clears the failure counter.
        user.failed_login_count = 0
        user.locked_until = None

        csrf_token, csrf_hash = _generate_csrf_token()
        sess = SessionModel(
            id=uuid7(),
            user_id=user.id,
            csrf_token_hash=csrf_hash,
            user_agent=user_agent,
            ip_address=ip_address,
            created_at=now,
            last_seen_at=now,
            absolute_expires_at=now + self._absolute_timeout,
            idle_expires_at=now + self._idle_timeout,
        )
        self._sessions.add(sess)
        self._session.flush()
        return sess, csrf_token, user

    def logout(self, session_id: uuid.UUID) -> None:
        self._sessions.revoke(session_id, datetime.now(UTC))

    def validate_session(
        self,
        session_id: uuid.UUID,
        csrf_token: str | None,
        is_state_changing: bool,
    ) -> tuple[User, SessionModel]:
        sess = self._sessions.get_by_id(session_id)
        if sess is None or sess.revoked_at is not None:
            raise SessionExpiredError()

        now = datetime.now(UTC)
        if now >= sess.absolute_expires_at or now >= sess.idle_expires_at:
            self._sessions.revoke(sess.id, now)
            raise SessionExpiredError()

        if is_state_changing:
            if csrf_token is None:
                raise CsrfError()
            if not secrets.compare_digest(_hash_csrf(csrf_token), sess.csrf_token_hash):
                raise CsrfError()
            self._sessions.update_last_seen(sess.id, now, now + self._idle_timeout)

        user = self._users.get_by_id(sess.user_id)
        if user is None or not user.is_active:
            raise SessionExpiredError()

        return user, sess

    def _verify_password(self, user: User, password: str) -> bool:
        try:
            hasher.verify(user.password_hash, password)
            return True
        except VerifyMismatchError:
            return False

    def _verify_against_dummy(self, password: str) -> None:
        with contextlib.suppress(VerifyMismatchError):
            hasher.verify(_dummy_hash(), password)

    def _record_failed_login(self, user: User, now: datetime) -> None:
        user.failed_login_count = (user.failed_login_count or 0) + 1
        if user.failed_login_count >= self._max_failed_attempts:
            user.locked_until = now + self._lockout_duration
