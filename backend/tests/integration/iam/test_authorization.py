# Effective-permission resolution on real PostgreSQL. Marker db.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import authorize, resolve_permissions
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError


@pytest.mark.db
def test_no_membership_yields_no_permissions(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_granted_role_permissions_resolve(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset(
        {catalogue.USERS_READ}
    )


@pytest.mark.db
def test_authorize_rejects_without_membership(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    with pytest.raises(MembershipRequiredError):
        authorize(
            iam_kit.session,
            user_id=user.id,
            org_id=iam_org_id,
            permission=catalogue.USERS_READ,
        )


@pytest.mark.db
def test_authorize_rejects_missing_permission(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    with pytest.raises(AuthorizationDeniedError):
        authorize(
            iam_kit.session,
            user_id=user.id,
            org_id=iam_org_id,
            permission=catalogue.USERS_DEACTIVATE,
        )


@pytest.mark.db
def test_inactive_user_has_no_permissions(iam_kit, iam_org_id) -> None:
    user = iam_kit.user(active=False)
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_inactive_membership_has_no_permissions(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id, active=False)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_revoked_grant_removes_permissions_immediately(iam_kit, iam_org_id) -> None:
    from datetime import UTC, datetime

    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    grant = iam_kit.grant(membership, role, iam_org_id)
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) != frozenset()

    grant.revoked_at = datetime.now(UTC)
    iam_kit.session.commit()
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_deactivated_role_removes_permissions(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    role.is_active = False
    iam_kit.session.commit()
    assert resolve_permissions(iam_kit.session, user.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_permissions_do_not_leak_across_organizations(iam_kit, iam_org_id) -> None:
    from pyrb.platform.ids import uuid7

    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    other_org = uuid7()
    assert resolve_permissions(iam_kit.session, user.id, other_org) == frozenset()


@pytest.mark.db
def test_system_role_is_visible_in_every_organization(iam_kit, iam_org_id) -> None:
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    role = iam_kit.role(system=True, codes=[catalogue.PERMISSIONS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    assert catalogue.PERMISSIONS_READ in resolve_permissions(iam_kit.session, user.id, iam_org_id)
