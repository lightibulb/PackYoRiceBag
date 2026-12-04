"""IAM repositories.

Write methods mutate loaded ORM objects instead of issuing bulk UPDATE statements.
Under P0.3 D11 (autoflush=False, expire_on_commit=False) a bulk UPDATE can leave the
Session identity map stale, so a later Session.get() in the SAME Session returns
pre-update state. For session revocation that is a security hazard: a revoked
session could still validate. Locking follows ADR-009: single-table key lookup,
predicate re-checked after the lock is acquired.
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

    def add(self, user: User) -> None:
        self._session.add(user)


class SessionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_by_id(self, session_id: uuid.UUID) -> SessionModel | None:
        return self._session.get(SessionModel, session_id)

    def add(self, session: SessionModel) -> None:
        self._session.add(session)

    def revoke(self, session_id: uuid.UUID, revoked_at: datetime) -> None:
        """Revoke once, preserving the first revocation instant.

        populate_existing refreshes the locked row into the identity map, so the
        guard is evaluated against committed state and the change is visible
        immediately in this Session. The command handler owns the commit.
        """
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

    def update_last_seen(
        self, session_id: uuid.UUID, last_seen: datetime, idle_expires_at: datetime
    ) -> None:
        """Slide the idle window.

        No row lock: this is a monotonic activity timestamp where concurrent
        activity may reorder harmlessly. Mutating the ORM object keeps the
        identity map consistent with what will be committed.
        """
        sess = self._session.get(SessionModel, session_id)
        if sess is None:
            return
        sess.last_seen_at = last_seen
        sess.idle_expires_at = idle_expires_at
