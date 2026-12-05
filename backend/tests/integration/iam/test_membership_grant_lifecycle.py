# ADR-021 / D-R5 regression: membership revocation cascades to grants; reactivation
# restores nothing; fresh assignment must be re-authorized. Real PostgreSQL. Marker db.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import resolve_permissions
from pyrb.modules.iam.application.commands import grants
from pyrb.modules.iam.infrastructure.authorization_repositories import GrantRepository


@pytest.mark.db
def test_membership_revocation_revokes_grants_and_removes_access(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    grant = iam_kit.grant(membership, role, iam_org_id)

    assert resolve_permissions(iam_kit.session, target.id, iam_org_id) != frozenset()

    context = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(iam_kit.session, context, user_id=target.id)

    assert membership.is_active is False
    iam_kit.session.refresh(grant)
    assert grant.revoked_at is not None
    assert resolve_permissions(iam_kit.session, target.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_reactivation_restores_membership_but_not_grants(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    grant = iam_kit.grant(membership, role, iam_org_id)

    revoke_ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(iam_kit.session, revoke_ctx, user_id=target.id)

    regrant_ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_GRANT])
    grants.handle_grant_membership(iam_kit.session, regrant_ctx, user_id=target.id)

    assert membership.is_active is True
    iam_kit.session.refresh(grant)
    assert grant.revoked_at is not None
    assert resolve_permissions(iam_kit.session, target.id, iam_org_id) == frozenset()


@pytest.mark.db
def test_fresh_authorized_grant_works_after_reactivation(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)

    revoke_ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(iam_kit.session, revoke_ctx, user_id=target.id)

    regrant_ctx = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.MEMBERSHIPS_GRANT, catalogue.USER_ROLES_GRANT, catalogue.USERS_READ],
    )
    grants.handle_grant_membership(iam_kit.session, regrant_ctx, user_id=target.id)
    grants.handle_grant_role(iam_kit.session, regrant_ctx, user_id=target.id, role_id=role.id)

    assert resolve_permissions(iam_kit.session, target.id, iam_org_id) == frozenset(
        {catalogue.USERS_READ}
    )


@pytest.mark.db
def test_other_organization_grants_are_untouched(iam_kit, iam_org_id) -> None:
    from pyrb.platform.ids import uuid7

    actor = iam_kit.user()
    target = iam_kit.user()
    other_org = uuid7()
    from pyrb.modules.org.infrastructure.models import Organization

    _other = Organization(
        id=other_org,
        code=f"other-{other_org}",
        name="Other Org",
        status="active",
    )
    iam_kit.session.add(_other)
    iam_kit.session.flush()

    membership_a = iam_kit.membership(target, iam_org_id)
    role_a = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership_a, role_a, iam_org_id)

    membership_b = iam_kit.membership(target, other_org)
    role_b = iam_kit.role(org_id=other_org, codes=[catalogue.ROLES_READ])
    grant_b = iam_kit.grant(membership_b, role_b, other_org)

    context = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(iam_kit.session, context, user_id=target.id)

    assert resolve_permissions(iam_kit.session, target.id, iam_org_id) == frozenset()
    iam_kit.session.refresh(grant_b)
    assert grant_b.revoked_at is None
    assert resolve_permissions(iam_kit.session, target.id, other_org) == frozenset(
        {catalogue.ROLES_READ}
    )


@pytest.mark.db
def test_revoked_grant_history_is_preserved_not_deleted(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)

    before = len(GrantRepository(iam_kit.session).list_for_membership(membership.id))
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(iam_kit.session, context, user_id=target.id)

    # list_for_membership returns only UNREVOKED grants, so it is now empty, but the
    # underlying row must still exist. Query all rows to prove soft retention.
    from sqlalchemy import select

    from pyrb.modules.iam.infrastructure.models import Grant

    all_rows = (
        iam_kit.session.execute(select(Grant).where(Grant.membership_id == membership.id))
        .scalars()
        .all()
    )
    assert len(all_rows) == before == 1
    assert all_rows[0].revoked_at is not None
