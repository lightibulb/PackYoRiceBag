# P1.2-R2 / D-A regression tests.
# Organization administrators cannot deactivate global accounts.
# Platform administrators can, and deactivation revokes all sessions atomically.
# Requires real PostgreSQL. Marker db.

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.auth_service import AuthService, SessionExpiredError
from pyrb.modules.iam.application.commands import platform_users
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository
from pyrb.platform.db import create_session_factory

PASSWORD = "correct-horse-battery"


def _service(session) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=100,
        lockout_duration=timedelta(minutes=1),
    )


def _platform_context(actor_id, *, deactivate: bool = False, activate: bool = False):
    codes = set()
    if deactivate:
        codes.add(catalogue.PLATFORM_USERS_DEACTIVATE)
    if activate:
        codes.add(catalogue.PLATFORM_USERS_ACTIVATE)
    return PlatformContext(user_id=actor_id, permissions=frozenset(codes))


@pytest.mark.db
def test_platform_deactivation_revokes_sessions_and_reactivation_does_not_revive_them(
    db_engine: Engine,
    iam_kit,
    iam_org_id,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    old_id = None

    try:
        actor = iam_kit.user()
        target = iam_kit.user()
        iam_kit.membership(target, iam_org_id)

        service = _service(session)
        sess, old_token, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()
        old_id = sess.id

        deactivate_ctx = _platform_context(actor.id, deactivate=True)
        platform_users.handle_platform_set_user_active(
            session,
            deactivate_ctx,
            user_id=target.id,
            active=False,
        )

        with pytest.raises(SessionExpiredError):
            service.validate_session(old_token, None, False)

        activate_ctx = _platform_context(actor.id, activate=True)
        platform_users.handle_platform_set_user_active(
            session,
            activate_ctx,
            user_id=target.id,
            active=True,
        )

        with pytest.raises(SessionExpiredError):
            service.validate_session(old_token, None, False)

        new_sess, new_token, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()

        user, _ = service.validate_session(new_token, None, False)
        assert user.id == target.id
        assert new_sess.id != old_id
    finally:
        session.close()

    assert old_id is not None
    verify = factory()
    try:
        old_row = verify.get(SessionModel, old_id)
        assert old_row is not None
        assert old_row.revoked_at is not None
    finally:
        verify.close()


@pytest.mark.db
def test_platform_deactivation_rollback_leaves_user_and_sessions_untouched(
    db_engine: Engine,
    iam_kit,
    iam_org_id,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    session_id = None
    target_id = None

    try:
        actor = iam_kit.user()
        target = iam_kit.user()
        iam_kit.membership(target, iam_org_id)
        target_id = target.id

        service = _service(session)
        sess, _, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()
        session_id = sess.id

        def _boom(self, user_id, revoked_at):
            raise RuntimeError("injected revocation failure")

        monkeypatch.setattr(SessionRepository, "revoke_all_for_user", _boom)

        ctx = _platform_context(actor.id, deactivate=True)
        with pytest.raises(RuntimeError):
            platform_users.handle_platform_set_user_active(
                session,
                ctx,
                user_id=target_id,
                active=False,
            )

        session.rollback()
    finally:
        session.close()

    assert session_id is not None
    assert target_id is not None

    verify = factory()
    try:
        user_row = verify.get(User, target_id)
        session_row = verify.get(SessionModel, session_id)

        assert user_row is not None
        assert session_row is not None

        assert user_row.is_active is True
        assert user_row.deactivated_at is None
        assert session_row.revoked_at is None
    finally:
        verify.close()
