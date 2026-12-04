# Regression tests for P1.2-R1 (cross-organization administration) and
# P1.2-R2 (deactivation must invalidate sessions; reactivation must not revive them).
# Real PostgreSQL required. Marker db.

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.auth_service import (
    AuthService,
    SessionExpiredError,
)
from pyrb.modules.iam.application.commands import users
from pyrb.modules.iam.domain.errors import UserNotFoundError
from pyrb.modules.iam.infrastructure.models import Session as SessionModel
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.iam.infrastructure.repositories import SessionRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "lifecycle-password"


def _auth_service(session) -> AuthService:
    return AuthService(
        session,
        idle_timeout=timedelta(hours=2),
        absolute_timeout=timedelta(days=7),
        max_failed_attempts=100,
        lockout_duration=timedelta(minutes=1),
    )


@pytest.mark.db
def test_admin_can_deactivate_member_of_own_organization(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    iam_kit.membership(target, iam_org_id)
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_DEACTIVATE])

    result = users.handle_set_user_active(iam_kit.session, context, user_id=target.id, active=False)

    assert result.is_active is False
    assert result.deactivated_at is not None


@pytest.mark.db
def test_admin_cannot_deactivate_user_without_membership(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    foreign = iam_kit.user()
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_DEACTIVATE])

    with pytest.raises(UserNotFoundError):
        users.handle_set_user_active(iam_kit.session, context, user_id=foreign.id, active=False)

    iam_kit.session.refresh(foreign)
    assert foreign.is_active is True
    assert foreign.deactivated_at is None


@pytest.mark.db
def test_admin_cannot_reactivate_unrelated_inactive_user(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    foreign = iam_kit.user(active=False)
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_ACTIVATE])

    with pytest.raises(UserNotFoundError):
        users.handle_set_user_active(iam_kit.session, context, user_id=foreign.id, active=True)

    iam_kit.session.refresh(foreign)
    assert foreign.is_active is False


@pytest.mark.db
def test_foreign_user_uuid_cannot_bypass_organization_boundary(iam_kit, iam_org_id) -> None:
    """A membership in a DIFFERENT organization must not authorize the actor."""
    actor = iam_kit.user()
    foreign = iam_kit.user()
    other_org = uuid7()
    iam_kit.membership(foreign, other_org)
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_DEACTIVATE])

    with pytest.raises(UserNotFoundError):
        users.handle_set_user_active(iam_kit.session, context, user_id=foreign.id, active=False)

    iam_kit.session.refresh(foreign)
    assert foreign.is_active is True


@pytest.mark.db
def test_deactivation_revokes_sessions_and_reactivation_does_not_revive_them(
    db_engine: Engine, iam_kit, iam_org_id
) -> None:
    """Full R2 lifecycle: login, deactivate, reactivate, old session still dead."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = iam_kit.user()
        target = iam_kit.user()
        iam_kit.membership(target, iam_org_id)
        context = iam_kit.context(
            actor.id,
            iam_org_id,
            [catalogue.USERS_DEACTIVATE, catalogue.USERS_ACTIVATE],
        )

        service = _auth_service(session)
        old_sess, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()
        old_id = old_sess.id

        users.handle_set_user_active(session, context, user_id=target.id, active=False)

        with pytest.raises(SessionExpiredError):
            service.validate_session(old_id, None, False)

        users.handle_set_user_active(session, context, user_id=target.id, active=True)

        with pytest.raises(SessionExpiredError):
            service.validate_session(old_id, None, False)

        new_sess, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()
        user, _ = service.validate_session(new_sess.id, None, False)
        assert user.id == target.id
        assert new_sess.id != old_id
    finally:
        session.close()

    verify = factory()
    try:
        row = verify.get(SessionModel, old_id)
        assert row is not None
        assert row.revoked_at is not None
    finally:
        verify.close()


@pytest.mark.db
def test_deactivation_rollback_leaves_user_and_sessions_untouched(
    db_engine: Engine, iam_kit, iam_org_id, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fault injection: a failure during revocation must not persist partial state."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = iam_kit.user()
        target = iam_kit.user()
        iam_kit.membership(target, iam_org_id)
        context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_DEACTIVATE])

        service = _auth_service(session)
        sess, _, _ = service.login(target.login_identity, PASSWORD, None, None)
        session.commit()
        session_id = sess.id
        target_id = target.id

        def _boom(self, user_id, revoked_at):
            raise RuntimeError("injected revocation failure")

        monkeypatch.setattr(SessionRepository, "revoke_all_for_user", _boom)

        with pytest.raises(RuntimeError):
            users.handle_set_user_active(session, context, user_id=target_id, active=False)
        session.rollback()
    finally:
        session.close()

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
