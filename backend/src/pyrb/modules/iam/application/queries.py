"""Org-scoped read services. Every list is bounded by the caller's organization."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.dto import PermissionView, RoleView, UserView
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
    RoleRepository,
)
from pyrb.modules.iam.infrastructure.models import Membership, Permission, Role, User


def role_view(role: Role) -> RoleView:
    return RoleView(
        role_id=role.id,
        org_id=role.org_id,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        is_active=role.is_active,
    )


def user_view(user: User) -> UserView:
    return UserView(
        user_id=user.id,
        login_identity=user.login_identity,
        display_name=user.display_name,
        is_active=user.is_active,
    )


def permission_view(permission: Permission) -> PermissionView:
    return PermissionView(
        code=permission.code, module=permission.module, description=permission.description
    )


def list_permissions(session: SASession) -> list[PermissionView]:
    return [permission_view(p) for p in PermissionRepository(session).list_catalogue()]


def list_roles(session: SASession, org_id: uuid.UUID) -> list[RoleView]:
    return [role_view(r) for r in RoleRepository(session).visible_in_org(org_id)]


def list_org_users(session: SASession, org_id: uuid.UUID) -> list[UserView]:
    stmt = (
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.org_id == org_id)
        .order_by(User.login_identity)
    )
    return [user_view(u) for u in session.execute(stmt).scalars().all()]
