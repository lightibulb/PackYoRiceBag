# P1.2 role and grant command regression tests.
# Requires real PostgreSQL. Marker db.

from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import grants, roles
from pyrb.modules.iam.domain.errors import (
    EscalationDeniedError,
    GrantConflictError,
    RoleProtectedError,
)


@pytest.mark.db
def test_create_role_rejects_permissions_the_actor_lacks(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.ROLES_CREATE])

    with pytest.raises(EscalationDeniedError):
        roles.handle_create_role(
            iam_kit.session,
            context,
            name="too-powerful",
            description="",
            permission_codes=frozenset({catalogue.USERS_DEACTIVATE}),
        )


@pytest.mark.db
def test_create_role_succeeds_within_actor_authority(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLES_CREATE, catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ],
    )

    role = roles.handle_create_role(
        iam_kit.session,
        context,
        name="reader",
        description="read only",
        permission_codes=frozenset({catalogue.USERS_READ}),
    )

    assert role.org_id == iam_org_id
    assert role.is_system is False


@pytest.mark.db
def test_system_role_cannot_be_updated(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    system_role = iam_kit.role(system=True, codes=[catalogue.USERS_READ])
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLES_UPDATE, catalogue.USERS_READ],
    )

    with pytest.raises(RoleProtectedError):
        roles.handle_update_role(
            iam_kit.session,
            context,
            role_id=system_role.id,
            name="renamed",
            description="",
        )


@pytest.mark.db
def test_grant_role_rejects_escalation(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    iam_kit.membership(target, iam_org_id)

    powerful = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_DEACTIVATE])
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USER_ROLES_GRANT])

    with pytest.raises(EscalationDeniedError):
        grants.handle_grant_role(
            iam_kit.session,
            context,
            user_id=target.id,
            role_id=powerful.id,
        )


@pytest.mark.db
def test_duplicate_grant_is_rejected(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)

    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.USER_ROLES_GRANT, catalogue.USERS_READ],
    )

    with pytest.raises(GrantConflictError):
        grants.handle_grant_role(
            iam_kit.session,
            context,
            user_id=target.id,
            role_id=role.id,
        )


@pytest.mark.db
def test_revoke_then_regrant_preserves_history(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    target = iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    first = iam_kit.grant(membership, role, iam_org_id)

    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [
            catalogue.USER_ROLES_GRANT,
            catalogue.USER_ROLES_REVOKE,
            catalogue.USERS_READ,
        ],
    )

    grants.handle_revoke_role(
        iam_kit.session,
        context,
        user_id=target.id,
        role_id=role.id,
    )

    second = grants.handle_grant_role(
        iam_kit.session,
        context,
        user_id=target.id,
        role_id=role.id,
    )

    assert first.revoked_at is not None
    assert second.revoked_at is None
    assert second.id != first.id
