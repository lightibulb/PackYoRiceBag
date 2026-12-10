# AC-02: every IAM mutation command enforces its own capability. Real PostgreSQL.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import grants, roles, users
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError

pytestmark = pytest.mark.db


def test_grant_membership_requires_capability(iam_kit, iam_org_id) -> None:
    actor, target = iam_kit.user(), iam_kit.user()
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_grant_membership(
            iam_kit.session, iam_kit.context(actor.id, iam_org_id, []), user_id=target.id
        )
    iam_kit.session.rollback()


def test_revoke_membership_requires_capability(iam_kit, iam_org_id) -> None:
    actor, target = iam_kit.user(), iam_kit.user()
    iam_kit.membership(target, iam_org_id)
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_revoke_membership(
            iam_kit.session, iam_kit.context(actor.id, iam_org_id, []), user_id=target.id
        )
    iam_kit.session.rollback()


def test_grant_and_revoke_role_require_capabilities(iam_kit, iam_org_id) -> None:
    actor, target = iam_kit.user(), iam_kit.user()
    iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    empty = iam_kit.context(actor.id, iam_org_id, [])
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_grant_role(iam_kit.session, empty, user_id=target.id, role_id=role.id)
    iam_kit.session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_revoke_role(iam_kit.session, empty, user_id=target.id, role_id=role.id)
    iam_kit.session.rollback()


def test_update_and_deactivate_role_require_capabilities(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id)
    empty = iam_kit.context(actor.id, iam_org_id, [])
    with pytest.raises(AuthorizationDeniedError):
        roles.handle_update_role(iam_kit.session, empty, role_id=role.id, name="n", description="")
    iam_kit.session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        roles.handle_deactivate_role(iam_kit.session, empty, role_id=role.id)
    iam_kit.session.rollback()


def test_create_user_requires_capability(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    with pytest.raises(AuthorizationDeniedError):
        users.handle_create_user(
            iam_kit.session,
            iam_kit.context(actor.id, iam_org_id, []),
            login_identity="x@example.com",
            password="password123",
            display_name="X",
        )
    iam_kit.session.rollback()
