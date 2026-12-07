"""Named-intent repositories for roles, permissions, memberships and grants.

These never commit: the command handler owns the transaction (P0.1 rule 22).
Writes mutate loaded ORM objects rather than issuing Core UPDATE/DELETE, because
autoflush=False and expire_on_commit=False (P0.3 D11) would otherwise leave the
identity map stale (P11C-06, P11C-08).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import or_, select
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

    def get_for_update(self, role_id: uuid.UUID) -> Role | None:
        """Exclusive lock for permission replacement (B4).

        The caller reads the current permission set, computes the assign/revoke
        diff, authorizes it, and replaces the set while holding this lock. Without
        it a concurrent addition can be removed by an actor who lacks REVOKE.
        """
        stmt = (
            select(Role)
            .where(Role.id == role_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_share(self, role_id: uuid.UUID) -> Role | None:
        """Shared lock for grant paths: a stable permission snapshot (B4).

        FOR SHARE is self-compatible, so concurrent grants do not block each other,
        but it conflicts with the FOR UPDATE held by permission replacement.
        """
        stmt = (
            select(Role)
            .where(Role.id == role_id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def visible_in_org(self, org_id: uuid.UUID) -> list[Role]:
        stmt = (
            select(Role)
            .where(or_(Role.org_id.is_(None), Role.org_id == org_id))
            .order_by(Role.name)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, role: Role) -> None:
        self._session.add(role)

    def permission_rows(self, role_id: uuid.UUID) -> list[RolePermission]:
        stmt = select(RolePermission).where(RolePermission.role_id == role_id)
        return list(self._session.execute(stmt).scalars().all())

    def replace_permissions(
        self,
        role_id: uuid.UUID,
        permission_ids: list[uuid.UUID],
    ) -> None:
        """Replace a role's permission set through the ORM, not a Core DELETE.

        The explicit flush after deletion is required: autoflush=False and the unit
        of work emits INSERTs before DELETEs, so re-adding a permission that is also
        being removed would otherwise violate uq_role_permission_role_perm.
        """
        for row in self.permission_rows(role_id):
            self._session.delete(row)
        self._session.flush()

        for permission_id in permission_ids:
            self._session.add(
                RolePermission(
                    id=uuid7(),
                    role_id=role_id,
                    permission_id=permission_id,
                )
            )


class MembershipRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID, org_id: uuid.UUID) -> Membership | None:
        stmt = select(Membership).where(
            Membership.user_id == user_id,
            Membership.org_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, user_id: uuid.UUID, org_id: uuid.UUID) -> Membership | None:
        """Exclusive lock serializing membership lifecycle against role grants (B3).

        Grant and revoke both take this lock and re-check is_active afterwards, so
        a grant cannot slip in between a revocation's enumeration and its commit.
        """
        stmt = (
            select(Membership)
            .where(
                Membership.user_id == user_id,
                Membership.org_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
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
        stmt = select(Grant).where(
            Grant.membership_id == membership_id,
            Grant.revoked_at.is_(None),
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_organization_grants(self, membership_id: uuid.UUID) -> list[Grant]:
        """Unrevoked grants whose role is NOT a platform role.

        The membership-revocation cascade uses this so an organization-scoped
        operation can never revoke platform authority (Batch A2). The invariant
        lives at the persistence boundary, not only in the command.
        """
        stmt = (
            select(Grant)
            .join(Role, Role.id == Grant.role_id)
            .where(
                Grant.membership_id == membership_id,
                Grant.revoked_at.is_(None),
                Role.is_platform.is_(False),
            )
            .order_by(Grant.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def active_platform_grant_ids(self, user_id: uuid.UUID, role_id: uuid.UUID) -> list[uuid.UUID]:
        """Ids of every active platform-role grant for a user, across memberships.

        Returned sorted so callers can lock in canonical order. No FOR UPDATE here:
        ADR-009 forbids joined locking reads.
        """
        stmt = (
            select(Grant.id)
            .join(Membership, Membership.id == Grant.membership_id)
            .join(Role, Role.id == Grant.role_id)
            .where(
                Membership.user_id == user_id,
                Grant.role_id == role_id,
                Grant.revoked_at.is_(None),
                Role.is_platform.is_(True),
            )
            .order_by(Grant.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_for_update(self, grant_id: uuid.UUID) -> Grant | None:
        """Single-table keyed lock with identity-map refresh (ADR-009)."""
        stmt = (
            select(Grant)
            .where(Grant.id == grant_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, grant: Grant) -> None:
        self._session.add(grant)

    def revoke(self, grant: Grant, when: datetime) -> None:
        grant.revoked_at = when
