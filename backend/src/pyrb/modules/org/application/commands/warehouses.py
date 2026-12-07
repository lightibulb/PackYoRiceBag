"""Warehouse lifecycle commands (Batch C).

Canonical lock order: organization -> branch -> warehouse.
Creation and activation require active organization AND active branch. Deactivation
is allowed for cleanup even if parents are inactive. Missing resources still raise
LookupError for compatibility with existing org API tests.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, GrantConflictError
from pyrb.modules.org.application.errors import BranchInactiveError, OrganizationInactiveError
from pyrb.modules.org.application.permissions import (
    WAREHOUSES_CREATE,
    WAREHOUSES_DEACTIVATE,
    WAREHOUSES_UPDATE,
)
from pyrb.modules.org.infrastructure.models import Warehouse
from pyrb.modules.org.infrastructure.repositories import (
    BranchRepository,
    OrganizationRepository,
    WarehouseRepository,
)
from pyrb.platform.ids import uuid7


def _lock_parents(
    session: SASession,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    *,
    require_active: bool,
) -> None:
    org = OrganizationRepository(session).get_for_share(org_id)
    if org is None:
        raise LookupError("Organization not found.")
    if require_active and org.status != "active":
        raise OrganizationInactiveError()
    branch = BranchRepository(session).get_for_share(branch_id, org_id)
    if branch is None:
        raise LookupError("Branch not found in this organization.")
    if require_active and branch.status != "active":
        raise BranchInactiveError()


def handle_create_warehouse(
    session: SASession, context: AuthorizationContext, *, branch_id: uuid.UUID, code: str, name: str
) -> Warehouse:
    if not context.has(WAREHOUSES_CREATE):
        raise AuthorizationDeniedError()
    _lock_parents(session, context.org_id, branch_id, require_active=True)
    warehouse = Warehouse(
        id=uuid7(),
        organization_id=context.org_id,
        branch_id=branch_id,
        code=code,
        name=name,
        status="active",
    )
    WarehouseRepository(session).add(warehouse)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Warehouse code already exists in this organization.") from exc
    return warehouse


def handle_deactivate_warehouse(
    session: SASession, context: AuthorizationContext, *, warehouse_id: uuid.UUID
) -> Warehouse:
    if not context.has(WAREHOUSES_DEACTIVATE):
        raise AuthorizationDeniedError()
    repo = WarehouseRepository(session)
    existing = repo.get_in_org(warehouse_id, context.org_id)
    if existing is None:
        raise LookupError("Warehouse not found in this organization.")
    _lock_parents(session, context.org_id, existing.branch_id, require_active=False)
    warehouse = repo.get_for_update(warehouse_id, context.org_id)
    if warehouse is None:
        raise LookupError("Warehouse not found in this organization.")
    warehouse.status = "inactive"
    session.commit()
    return warehouse


def handle_activate_warehouse(
    session: SASession, context: AuthorizationContext, *, warehouse_id: uuid.UUID
) -> Warehouse:
    if not context.has(WAREHOUSES_UPDATE):
        raise AuthorizationDeniedError()
    repo = WarehouseRepository(session)
    existing = repo.get_in_org(warehouse_id, context.org_id)
    if existing is None:
        raise LookupError("Warehouse not found in this organization.")
    _lock_parents(session, context.org_id, existing.branch_id, require_active=True)
    warehouse = repo.get_for_update(warehouse_id, context.org_id)
    if warehouse is None:
        raise LookupError("Warehouse not found in this organization.")
    warehouse.status = "active"
    session.commit()
    return warehouse
