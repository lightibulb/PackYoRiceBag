"""Named-intent repositories for roles, permissions, memberships and grants.

These never commit: the command handler owns the transaction (P0.1 rule 22).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Permission,
    Role,
    RolePermission,
)
from pyrb.platform.ids import uuid7


class PermissionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_catalogue(self) -> list[Permission]:
        stmt = select(Permission).order_by(Permission.code)
        return list(self._session.execute(stmt).scalars().all())

    def by_codes(self, codes: frozenset[str]) -> list[Permission]:
        if not codes:
            return []
        stmt = select(Permission).where(Permission.code.in_(codes))
        return list(self._session.execute(stmt).scalars().all())

    def codes_for_role(self, role_id: uuid.UUID) -> frozenset[str]:
        stmt = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id, Permission.is_active.is_(True))
        )
        return frozenset(self._session.execute(stmt).scalars().all())


class RoleRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get(self, role_id: uuid.UUID) -> Role | None:
        return self._session.get(Role, role_id)

    def visible_in_org(self, org_id: uuid.UUID) -> list[Role]:
        stmt = (
            select(Role)
            .where(or_(Role.org_id.is_(None), Role.org_id == org_id))
            .order_by(Role.name)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, role: Role) -> None:
        self._session.add(role)

    def replace_permissions(self, role_id: uuid.UUID, permission_ids: list[uuid.UUID]) -> None:
        self._session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        for permission_id in permission_ids:
            self._session.add(
                RolePermission(id=uuid7(), role_id=role_id, permission_id=permission_id)
            )


class MembershipRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID, org_id: uuid.UUID) -> Membership | None:
        stmt = select(Membership).where(Membership.user_id == user_id, Membership.org_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_org(self, org_id: uuid.UUID) -> list[Membership]:
        stmt = select(Membership).where(Membership.org_id == org_id)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, membership: Membership) -> None:
        self._session.add(membership)


class GrantRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def active(self, membership_id: uuid.UUID, role_id: uuid.UUID) -> Grant | None:
        stmt = select(Grant).where(
            Grant.membership_id == membership_id,
            Grant.role_id == role_id,
            Grant.revoked_at.is_(None),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_membership(self, membership_id: uuid.UUID) -> list[Grant]:
        stmt = select(Grant).where(Grant.membership_id == membership_id, Grant.revoked_at.is_(None))
        return list(self._session.execute(stmt).scalars().all())

    def add(self, grant: Grant) -> None:
        self._session.add(grant)

    def revoke(self, grant: Grant, when: datetime) -> None:
        grant.revoked_at = when
