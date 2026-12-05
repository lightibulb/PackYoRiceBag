"""Org repositories. All reads/writes are strictly scoped to the actor's organization."""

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


class BranchRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, branch_id: uuid.UUID, org_id: uuid.UUID) -> Branch | None:
        stmt = select(Branch).where(Branch.id == branch_id, Branch.organization_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_org(self, org_id: uuid.UUID) -> list[Branch]:
        stmt = select(Branch).where(Branch.organization_id == org_id).order_by(Branch.name)
        return list(self._session.execute(stmt).scalars().all())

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

    def list_in_org(self, org_id: uuid.UUID, branch_id: uuid.UUID | None = None) -> list[Warehouse]:
        stmt = select(Warehouse).where(Warehouse.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(Warehouse.branch_id == branch_id)
        stmt = stmt.order_by(Warehouse.name)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, warehouse: Warehouse) -> None:
        self._session.add(warehouse)
