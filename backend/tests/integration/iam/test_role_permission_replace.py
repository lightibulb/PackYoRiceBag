# P11C-08 regression: replace_permissions must go through the ORM and flush deletes
# before inserts, so re-adding a retained permission does not hit the unique index.
# Requires real PostgreSQL. Marker db.

from __future__ import annotations

import pytest

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
    RoleRepository,
)


@pytest.mark.db
def test_replace_permissions_readds_retained_code(iam_kit, iam_org_id) -> None:
    role = iam_kit.role(
        org_id=iam_org_id,
        codes=[catalogue.USERS_READ, catalogue.ROLES_READ],
    )

    roles = RoleRepository(iam_kit.session)
    permissions = PermissionRepository(iam_kit.session)

    assert len(roles.permission_rows(role.id)) == 2

    retained = permissions.by_codes(frozenset({catalogue.USERS_READ}))
    roles.replace_permissions(role.id, [permission.id for permission in retained])
    iam_kit.session.commit()

    assert permissions.codes_for_role(role.id) == frozenset({catalogue.USERS_READ})
    assert len(roles.permission_rows(role.id)) == 1


@pytest.mark.db
def test_replace_permissions_can_clear_all(iam_kit, iam_org_id) -> None:
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])

    roles = RoleRepository(iam_kit.session)
    roles.replace_permissions(role.id, [])
    iam_kit.session.commit()

    assert roles.permission_rows(role.id) == []
