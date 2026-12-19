"""IAM repositories.

Write methods mutate loaded ORM objects instead of issuing bulk UPDATE statements.
Under P0.3 D11 (autoflush=False, expire_on_commit=False) a bulk UPDATE can leave the
Session identity map stale, so a later Session.get() in the SAME Session returns
pre-update state. Locking follows ADR-009: single-table key lookup, predicate
re-checked after the lock is acquired.

Canonical lock order for account lifecycle: iam.user BEFORE iam.session.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User


class UserRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_by_login_identity(self, login_identity: str) -> User | None:
        stmt = select(User).where(User.login_identity == login_identity)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_id_for_update(self, user_id: uuid.UUID) -> User | None:
        """Lock the user row and refresh it into the identity map.

        populate_existing is required so the caller re-checks predicates against
        committed state rather than a pre-lock in-memory copy.
        """
        stmt = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_id_for_key_share(self, user_id: uuid.UUID) -> User | None:
        """FOR KEY SHARE: the lock an audit FK takes, acquired early (B2).

        Self-compatible, so concurrent readers do not block each other, but it
        conflicts with FOR UPDATE held by account deactivation. Establishing
        iam.user before iam.session removes the reverse-order cycle.
        """
        stmt = (
            select(User)
            .where(User.id == user_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, user: User) -> None:
        self._session.add(user)


class SessionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_by_id(self, session_id: uuid.UUID) -> SessionModel | None:
        return self._session.get(SessionModel, session_id)

    def get_by_token_hash(self, token_hash: str) -> SessionModel | None:
        stmt = select(SessionModel).where(SessionModel.token_hash == token_hash)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, session_id: uuid.UUID) -> SessionModel | None:
        """Lock and refresh the session row so callers decide on current state."""
        stmt = (
            select(SessionModel)
            .where(SessionModel.id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, session: SessionModel) -> None:
        self._session.add(session)

    def revoke(self, session_id: uuid.UUID, revoked_at: datetime) -> None:
        """Revoke once, preserving the first revocation instant."""
        stmt = (
            select(SessionModel)
            .where(SessionModel.id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        sess = self._session.execute(stmt).scalar_one_or_none()
        if sess is None:
            return
        if sess.revoked_at is None:
            sess.revoked_at = revoked_at

    def active_for_user_for_update(self, user_id: uuid.UUID) -> list[SessionModel]:
        """Lock every unrevoked session of one user. Single-table lookup, no join."""
        stmt = (
            select(SessionModel)
            .where(
                SessionModel.user_id == user_id,
                SessionModel.revoked_at.is_(None),
            )
            .order_by(SessionModel.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self._session.execute(stmt).scalars().all())

    def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> int:
        """Durably revoke all outstanding sessions. Caller owns the commit (R2).

        Rows are ordered by id so concurrent revocations acquire locks in a
        deterministic order. Already-revoked rows keep their original instant.
        """
        rows = self.active_for_user_for_update(user_id)
        for row in rows:
            row.revoked_at = revoked_at
        return len(rows)

    def update_last_seen(
        self, session_id: uuid.UUID, last_seen: datetime, idle_expires_at: datetime
    ) -> SessionModel | None:
        """Lock, refresh, slide monotonically, and RETURN the authoritative row.

        B1: the caller must decide validity on the row observed UNDER THE LOCK,
        not on an earlier unlocked read. A revoked session is never slid forward,
        and an older or equal timestamp is a no-op (R9 monotonicity preserved).
        """
        stmt = (
            select(SessionModel)
            .where(SessionModel.id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        sess = self._session.execute(stmt).scalar_one_or_none()
        if sess is None:
            return None
        if sess.revoked_at is not None:
            return sess
        if sess.last_seen_at >= last_seen:
            return sess
        sess.last_seen_at = last_seen
        sess.idle_expires_at = idle_expires_at
        return sess
