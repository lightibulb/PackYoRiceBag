"""Org repositories. All reads/writes are strictly scoped to the actor's organization.

Batch C canonical lock order for lifecycle operations:
    org.organization -> org.branch -> org.warehouse

FOR SHARE locks are used on parents to block deactivation while children are being
created or activated. FOR UPDATE locks are used on the row being transitioned.
Every locking read uses populate_existing=True so post-lock predicates see committed
state, not a stale identity-map copy.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse


class OrganizationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get(self, org_id: uuid.UUID) -> Organization | None:
        return self._session.get(Organization, org_id)

    def get_for_share(self, org_id: uuid.UUID) -> Organization | None:
        stmt = (
            select(Organization)
            .where(Organization.id == org_id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, org_id: uuid.UUID) -> Organization | None:
        stmt = (
            select(Organization)
            .where(Organization.id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def find_by_code(self, code: str) -> Organization | None:
        stmt = select(Organization).where(Organization.code == code)
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, organization: Organization) -> None:
        self._session.add(organization)


class BranchRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, branch_id: uuid.UUID, org_id: uuid.UUID) -> Branch | None:
        stmt = select(Branch).where(Branch.id == branch_id, Branch.organization_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_share(self, branch_id: uuid.UUID, org_id: uuid.UUID) -> Branch | None:
        stmt = (
            select(Branch)
            .where(Branch.id == branch_id, Branch.organization_id == org_id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, branch_id: uuid.UUID, org_id: uuid.UUID) -> Branch | None:
        stmt = (
            select(Branch)
            .where(Branch.id == branch_id, Branch.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_org(self, org_id: uuid.UUID) -> list[Branch]:
        stmt = select(Branch).where(Branch.organization_id == org_id).order_by(Branch.name)
        return list(self._session.execute(stmt).scalars().all())

    def find_by_code(self, org_id: uuid.UUID, code: str) -> Branch | None:
        stmt = select(Branch).where(
            Branch.organization_id == org_id,
            Branch.code == code,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def has_active_branch(
        self, org_id: uuid.UUID, *, exclude_branch_id: uuid.UUID | None = None
    ) -> bool:
        stmt = select(Branch.id).where(
            Branch.organization_id == org_id,
            Branch.status == "active",
        )
        if exclude_branch_id is not None:
            stmt = stmt.where(Branch.id != exclude_branch_id)
        stmt = stmt.limit(1)
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def has_active_warehouses(self, branch_id: uuid.UUID) -> bool:
        stmt = (
            select(Warehouse.id)
            .where(Warehouse.branch_id == branch_id, Warehouse.status == "active")
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def add(self, branch: Branch) -> None:
        self._session.add(branch)


class WarehouseRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, warehouse_id: uuid.UUID, org_id: uuid.UUID) -> Warehouse | None:
        stmt = select(Warehouse).where(
            Warehouse.id == warehouse_id, Warehouse.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, warehouse_id: uuid.UUID, org_id: uuid.UUID) -> Warehouse | None:
        stmt = (
            select(Warehouse)
            .where(Warehouse.id == warehouse_id, Warehouse.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_org(self, org_id: uuid.UUID, branch_id: uuid.UUID | None = None) -> list[Warehouse]:
        stmt = select(Warehouse).where(Warehouse.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(Warehouse.branch_id == branch_id)
        stmt = stmt.order_by(Warehouse.name)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, warehouse: Warehouse) -> None:
        self._session.add(warehouse)
