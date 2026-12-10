# P1R-2 P1: role creation vs permission-assignment separation. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import roles
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, EscalationDeniedError
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Role

pytestmark = pytest.mark.db


def test_create_empty_role_with_roles_create_only_succeeds(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    role = roles.handle_create_role(
        iam_kit.session,
        iam_kit.context(actor.id, iam_org_id, [catalogue.ROLES_CREATE]),
        name="empty",
        description="",
        permission_codes=frozenset(),
    )
    assert role.org_id == iam_org_id


def test_create_role_with_permissions_requires_assign(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.ROLES_CREATE, catalogue.USERS_READ])
    with pytest.raises(EscalationDeniedError):
        roles.handle_create_role(
            iam_kit.session,
            ctx,
            name="sneaky",
            description="",
            permission_codes=frozenset({catalogue.USERS_READ}),
        )
    iam_kit.session.rollback()
    assert (
        iam_kit.session.execute(select(Role).where(Role.name == "sneaky")).scalar_one_or_none()
        is None
    )


def test_create_role_with_both_capabilities_succeeds(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLES_CREATE, catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ],
    )
    role = roles.handle_create_role(
        iam_kit.session,
        ctx,
        name="reader",
        description="",
        permission_codes=frozenset({catalogue.USERS_READ}),
    )
    assert PermissionRepository(iam_kit.session).codes_for_role(role.id) == frozenset(
        {catalogue.USERS_READ}
    )


def test_assign_without_roles_create_cannot_create(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ],
    )
    with pytest.raises(AuthorizationDeniedError):
        roles.handle_create_role(
            iam_kit.session,
            ctx,
            name="x",
            description="",
            permission_codes=frozenset({catalogue.USERS_READ}),
        )
    iam_kit.session.rollback()


def test_direct_command_cannot_bypass_route_guard(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    with pytest.raises(AuthorizationDeniedError):
        roles.handle_create_role(
            iam_kit.session,
            iam_kit.context(actor.id, iam_org_id, []),
            name="no-cap",
            description="",
            permission_codes=frozenset(),
        )
    iam_kit.session.rollback()


def test_out_of_scope_permission_denied_even_with_assign(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLES_CREATE, catalogue.ROLE_PERMISSIONS_ASSIGN],
    )
    with pytest.raises(EscalationDeniedError):
        roles.handle_create_role(
            iam_kit.session,
            ctx,
            name="esc",
            description="",
            permission_codes=frozenset({catalogue.USERS_DEACTIVATE}),
        )
    iam_kit.session.rollback()


def test_failed_assignment_leaves_no_role(iam_kit, iam_org_id, monkeypatch) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(
        actor.id,
        iam_org_id,
        [catalogue.ROLES_CREATE, catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ],
    )

    def boom(self, role_id, permission_ids):
        raise RuntimeError("injected assignment failure")

    from pyrb.modules.iam.infrastructure.authorization_repositories import RoleRepository

    monkeypatch.setattr(RoleRepository, "replace_permissions", boom)
    with pytest.raises(RuntimeError):
        roles.handle_create_role(
            iam_kit.session,
            ctx,
            name="partial",
            description="",
            permission_codes=frozenset({catalogue.USERS_READ}),
        )
    iam_kit.session.rollback()
    assert (
        iam_kit.session.execute(select(Role).where(Role.name == "partial")).scalar_one_or_none()
        is None
    )
