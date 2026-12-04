"""IAM repositories."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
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
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id, SessionModel.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )
        self._session.execute(stmt)

    def update_last_seen(
        self, session_id: uuid.UUID, last_seen: datetime, idle_expires_at: datetime
    ) -> None:
        stmt = (
            update(SessionModel)
            .where(SessionModel.id == session_id)
            .values(last_seen_at=last_seen, idle_expires_at=idle_expires_at)
        )
        self._session.execute(stmt)
