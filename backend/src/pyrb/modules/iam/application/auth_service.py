"""Authentication service (P1.1c, ADR-010; concurrency hardened by P1.2-R3).

Server-side sessions with Argon2id verification, CSRF issuance, idle and absolute
expiry, immediate revocation, failed-login lockout, and timing-equalized responses.

Concurrency strategy (audit finding R3):
  1. Look up the identity with NO lock. Unknown identities still pay an Argon2 verify
     so account existence cannot be inferred from latency.
  2. Run Argon2 with NO row lock held. Hashing is expensive; holding a lock across it
     would serialise the whole login path and risk lock timeouts.
  3. Acquire SELECT ... FOR UPDATE on iam.user with populate_existing, which both
     serialises contenders and refreshes the identity map from the locked row.
  4. Re-read the clock and take EVERY counter and lockout decision inside that one
     critical section, so the increment and the threshold comparison can never
     observe different states.

A locked account rejects even a correct password and does NOT increment the counter,
so hammering a locked account cannot extend its lockout. An expired lock grants a
fresh window. A successful login clears the counter.

Canonical lock order is iam.user BEFORE iam.session, matching handle_set_user_active.
validate_session takes FOR KEY SHARE on iam.user (Batch B2) before locking the
session, so it cannot form a cycle with platform deactivation.

The service never commits; the calling command handler owns the transaction
(P0.1 rule 22). The row lock is released when that handler commits or rolls back.
"""

from __future__ import annotations

import contextlib
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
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


class AccountLockedError(AuthenticationError):
    """Threshold crossed and a NEW lock was applied.

    Subclass of AuthenticationError so the HTTP contract and every existing
    caller are unchanged. The command handler uses the type to emit the
    auth.account.locked audit event that the catalogue always declared.
    """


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


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """Computed once on first use, not at import time."""
    return hasher.hash("pyrb-timing-equalization-dummy")


def hash_password(password: str) -> str:
    """Hash a password with Argon2id. Never log the input or the output."""
    return hasher.hash(password)


def _hash_csrf(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _hash_session_token(token: str) -> str:
    """Store/look up only a digest of the high-entropy session bearer token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generate_session_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, _hash_session_token(token)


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
    ) -> tuple[SessionModel, str, str, User]:
        candidate = self._users.get_by_login_identity(login_identity)
        if candidate is None:
            self._verify_against_dummy(password)
            raise AuthenticationError()

        # Step 2: expensive hashing, deliberately outside any row lock.
        verified_hash = candidate.password_hash
        password_ok = self._verify_password(candidate, password)
        replacement_hash = (
            hash_password(password)
            if password_ok and self._needs_password_rehash(verified_hash)
            else None
        )

        # Step 3: serialise contenders and refresh from the locked row.
        user = self._users.get_by_id_for_update(candidate.id)
        if user is None:
            raise AuthenticationError()
        now = datetime.now(UTC)

        if user.locked_until is not None:
            if now < user.locked_until:
                raise AuthenticationError()
            user.failed_login_count = 0
            user.locked_until = None

        if not password_ok:
            user.failed_login_count += 1
            if user.failed_login_count >= self._max_failed_attempts:
                user.locked_until = now + self._lockout_duration
                self._session.flush()
                raise AccountLockedError()
            self._session.flush()
            raise AuthenticationError()

        if not user.is_active:
            raise AuthenticationError()

        # Persist a parameter upgrade only after every success check, and only
        # if the locked row still holds the hash this attempt actually verified.
        # A concurrent successful rehash has already changed the stored hash;
        # overwriting it with another hash would be stale work at best.
        if replacement_hash is not None and user.password_hash == verified_hash:
            user.password_hash = replacement_hash

        user.failed_login_count = 0
        user.locked_until = None

        session_token, token_hash = _generate_session_token()
        csrf_token, csrf_hash = _generate_csrf_token()
        sess = SessionModel(
            id=uuid7(),
            user_id=user.id,
            token_hash=token_hash,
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
        return sess, session_token, csrf_token, user

    def logout(self, session_id: uuid.UUID) -> None:
        self._sessions.revoke(session_id, datetime.now(UTC))

    def check_logout(
        self, session_token: str | None, csrf_token: str | None
    ) -> tuple[User, uuid.UUID] | None:
        """Revoke a live session, requiring CSRF unless it has already expired.

        Nonexistent and already-revoked sessions are no-ops so a public logout
        cannot amplify audit writes. Expired sessions may be cleared without a
        CSRF token (logout must still succeed with an expired cookie). Lock
        order stays iam.user before iam.session, as in validate_session.
        """
        if not session_token:
            return None
        candidate = self._sessions.get_by_token_hash(_hash_session_token(session_token))
        if candidate is None:
            return None
        user = self._users.get_by_id_for_key_share(candidate.user_id)
        locked = self._sessions.get_by_id_for_update(candidate.id)
        if locked is None or locked.revoked_at is not None:
            return None
        now = datetime.now(UTC)
        expired = now >= locked.absolute_expires_at or now >= locked.idle_expires_at
        if not expired:
            if csrf_token is None:
                raise CsrfError()
            if not secrets.compare_digest(_hash_csrf(csrf_token), locked.csrf_token_hash):
                raise CsrfError()
        locked.revoked_at = now
        if user is None:
            return None
        return user, locked.id

    def validate_session(
        self,
        session_token: str,
        csrf_token: str | None,
        is_state_changing: bool,
    ) -> tuple[User, SessionModel]:
        """Decide validity on state observed UNDER THE LOCK (B1).

        Lock order is iam.user BEFORE iam.session (B2). FOR KEY SHARE on the user
        is the lock an audit-event foreign key takes later in the request, acquired
        early so a concurrent platform deactivation cannot form a cycle.
        """
        candidate = self._sessions.get_by_token_hash(_hash_session_token(session_token))
        if candidate is None or candidate.revoked_at is not None:
            raise SessionExpiredError()
        session_id = candidate.id
        now = datetime.now(UTC)
        if now >= candidate.absolute_expires_at or now >= candidate.idle_expires_at:
            self._sessions.revoke(session_id, now)
            raise SessionExpiredError()
        if is_state_changing:
            if csrf_token is None:
                raise CsrfError()
            if not secrets.compare_digest(_hash_csrf(csrf_token), candidate.csrf_token_hash):
                raise CsrfError()

        user = self._users.get_by_id_for_key_share(candidate.user_id)
        if user is None or not user.is_active:
            raise SessionExpiredError()

        locked = self._sessions.update_last_seen(session_id, now, now + self._idle_timeout)
        if locked is None or locked.revoked_at is not None:
            raise SessionExpiredError()
        decided_at = datetime.now(UTC)
        if decided_at >= locked.absolute_expires_at or decided_at >= locked.idle_expires_at:
            self._sessions.revoke(locked.id, decided_at)
            raise SessionExpiredError()
        return user, locked

    @staticmethod
    def _needs_password_rehash(password_hash: str) -> bool:
        try:
            return hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return False

    def _verify_password(self, user: User, password: str) -> bool:
        try:
            hasher.verify(user.password_hash, password)
            return True
        except VerifyMismatchError:
            return False

    def _verify_against_dummy(self, password: str) -> None:
        with contextlib.suppress(VerifyMismatchError):
            hasher.verify(_dummy_hash(), password)
