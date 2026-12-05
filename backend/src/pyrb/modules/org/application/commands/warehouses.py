"""Warehouse lifecycle commands."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import GrantConflictError
from pyrb.modules.org.infrastructure.models import Warehouse
from pyrb.modules.org.infrastructure.repositories import BranchRepository, WarehouseRepository
from pyrb.platform.ids import uuid7


def handle_create_warehouse(
    session: SASession, context: AuthorizationContext, *, branch_id: uuid.UUID, code: str, name: str
) -> Warehouse:
    # Verify branch belongs to the actor's organization
    branch = BranchRepository(session).get_in_org(branch_id, context.org_id)
    if branch is None:
        raise LookupError("Branch not found in this organization.")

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
    repo = WarehouseRepository(session)
    warehouse = repo.get_in_org(warehouse_id, context.org_id)
    if warehouse is None:
        raise LookupError("Warehouse not found in this organization.")
    warehouse.status = "inactive"
    session.commit()
    return warehouse
