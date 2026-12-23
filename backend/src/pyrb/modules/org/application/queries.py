"""Org read services and view builders.

Application layer owns the infrastructure import (P0.2 D6): routes never touch ORM
models or repositories directly. Command handlers return ORM objects; this module
converts them to frozen views for the API.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.application.dto import BranchView, OrganizationView, WarehouseView
from pyrb.modules.org.infrastructure.models import Branch, Warehouse
from pyrb.modules.org.infrastructure.repositories import (
    BranchRepository,
    OrganizationRepository,
    WarehouseRepository,
)


def branch_view(branch: Branch) -> BranchView:
    return BranchView(
        id=branch.id,
        organization_id=branch.organization_id,
        code=branch.code,
        name=branch.name,
        status=branch.status,
    )


def warehouse_view(warehouse: Warehouse) -> WarehouseView:
    return WarehouseView(
        id=warehouse.id,
        organization_id=warehouse.organization_id,
        branch_id=warehouse.branch_id,
        code=warehouse.code,
        name=warehouse.name,
        status=warehouse.status,
    )


def get_warehouse(
    session: SASession, warehouse_id: uuid.UUID, org_id: uuid.UUID
) -> WarehouseView | None:
    """Public read facade for foreign modules (P3.4 receiving). DTO only."""
    warehouse = WarehouseRepository(session).get_in_org(warehouse_id, org_id)
    return None if warehouse is None else warehouse_view(warehouse)


def list_branches(session: SASession, org_id: uuid.UUID) -> list[BranchView]:
    return [branch_view(b) for b in BranchRepository(session).list_in_org(org_id)]


def list_warehouses(
    session: SASession, org_id: uuid.UUID, branch_id: uuid.UUID | None = None
) -> list[WarehouseView]:
    return [warehouse_view(w) for w in WarehouseRepository(session).list_in_org(org_id, branch_id)]


def get_branch(session: SASession, branch_id: uuid.UUID, org_id: uuid.UUID) -> BranchView | None:
    """Public read facade for foreign modules (Batch F).

    Returns a DTO, never an ORM object, so a caller cannot reach org tables.
    Scoped by organization: a foreign branch is indistinguishable from a
    missing one, which avoids leaking cross-tenant existence.
    """
    branch = BranchRepository(session).get_in_org(branch_id, org_id)
    return None if branch is None else branch_view(branch)


def lock_organization_for_share(session: SASession, org_id: uuid.UUID) -> OrganizationView | None:
    """Public locking read for foreign modules (ADR-028). DTO only.

    FOR SHARE blocks a concurrent deactivation UPDATE, so a protected
    write and a deactivation serialize on the organization row.
    """
    org = OrganizationRepository(session).get_for_share(org_id)
    if org is None:
        return None
    return OrganizationView(id=org.id, code=org.code, name=org.name, status=org.status)
