# D-R4 regression: assignment and revocation of role permissions are separately
# authorized. Real PostgreSQL. Marker db.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import roles
from pyrb.modules.iam.domain.errors import EscalationDeniedError
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository


def _codes(iam_kit, role_id):
    return PermissionRepository(iam_kit.session).codes_for_role(role_id)


@pytest.mark.db
def test_assign_only_can_add_but_not_remove(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ, catalogue.ROLES_READ],
    )

    result = roles.handle_replace_role_permissions(
        iam_kit.session,
        context,
        role_id=role.id,
        permission_codes=frozenset({catalogue.USERS_READ, catalogue.ROLES_READ}),
    )
    assert result == frozenset({catalogue.USERS_READ, catalogue.ROLES_READ})
    assert _codes(iam_kit, role.id) == frozenset({catalogue.USERS_READ, catalogue.ROLES_READ})

    # Same actor lacks REVOKE, so removing ROLES_READ must be denied.
    with pytest.raises(EscalationDeniedError):
        roles.handle_replace_role_permissions(
            iam_kit.session,
            context,
            role_id=role.id,
            permission_codes=frozenset({catalogue.USERS_READ}),
        )


@pytest.mark.db
def test_revoke_only_can_remove_but_not_add(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ, catalogue.ROLES_READ])
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLE_PERMISSIONS_REVOKE, catalogue.USERS_READ],
    )

    result = roles.handle_replace_role_permissions(
        iam_kit.session,
        context,
        role_id=role.id,
        permission_codes=frozenset({catalogue.USERS_READ}),
    )
    assert result == frozenset({catalogue.USERS_READ})
    assert _codes(iam_kit, role.id) == frozenset({catalogue.USERS_READ})

    # Same actor lacks ASSIGN, so re-adding must be denied.
    with pytest.raises(EscalationDeniedError):
        roles.handle_replace_role_permissions(
            iam_kit.session,
            context,
            role_id=role.id,
            permission_codes=frozenset({catalogue.USERS_READ, catalogue.ROLES_READ}),
        )


@pytest.mark.db
def test_both_capabilities_perform_mixed_change(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [
            catalogue.ROLE_PERMISSIONS_ASSIGN,
            catalogue.ROLE_PERMISSIONS_REVOKE,
            catalogue.USERS_READ,
            catalogue.ROLES_READ,
            catalogue.PERMISSIONS_READ,
        ],
    )

    result = roles.handle_replace_role_permissions(
        iam_kit.session,
        context,
        role_id=role.id,
        permission_codes=frozenset({catalogue.ROLES_READ, catalogue.PERMISSIONS_READ}),
    )
    assert result == frozenset({catalogue.ROLES_READ, catalogue.PERMISSIONS_READ})
    assert _codes(iam_kit, role.id) == frozenset({catalogue.ROLES_READ, catalogue.PERMISSIONS_READ})


@pytest.mark.db
def test_unauthorized_mixed_change_applies_nothing(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    before = _codes(iam_kit, role.id)
    # Holds ASSIGN but not REVOKE; attempts to swap USERS_READ for ROLES_READ.
    context = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ, catalogue.ROLES_READ],
    )

    with pytest.raises(EscalationDeniedError):
        roles.handle_replace_role_permissions(
            iam_kit.session,
            context,
            role_id=role.id,
            permission_codes=frozenset({catalogue.ROLES_READ}),
        )

    assert _codes(iam_kit, role.id) == before


@pytest.mark.db
def test_noop_change_requires_no_capability(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    # Actor holds the code but neither ASSIGN nor REVOKE; set is unchanged.
    context = iam_kit.context(actor.id, iam_org_id, [catalogue.USERS_READ])

    result = roles.handle_replace_role_permissions(
        iam_kit.session,
        context,
        role_id=role.id,
        permission_codes=frozenset({catalogue.USERS_READ}),
    )
    assert result == frozenset({catalogue.USERS_READ})
    assert _codes(iam_kit, role.id) == frozenset({catalogue.USERS_READ})
