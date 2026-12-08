"""Warehouse lifecycle commands.

Batch C added lifecycle integrity. Batch D adds audit coverage.

Canonical lock order: organization -> branch -> warehouse.

Every committed transition records an audit event in the SAME transaction. An
idempotent no-op records nothing.

Missing resources still raise LookupError for compatibility with existing org API
tests. Batch K will align the full RFC 9457 error contract.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.application.errors import (
    BranchInactiveError,
    OrganizationInactiveError,
    OrgCodeConflictError,
)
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
from pyrb.platform.audit.catalogue import (
    CATEGORY_ORGANIZATIONAL,
    ORG_WAREHOUSE_ACTIVATED,
    ORG_WAREHOUSE_CREATED,
    ORG_WAREHOUSE_DEACTIVATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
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


def _audit(
    session: SASession,
    context: AuthorizationContext,
    action: str,
    warehouse_id: uuid.UUID,
    metadata: dict,
) -> None:
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="warehouse", id=str(warehouse_id)),
            metadata=metadata,
        )
    )


def handle_create_warehouse(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID,
    code: str,
    name: str,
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
    _audit(
        session,
        context,
        ORG_WAREHOUSE_CREATED,
        warehouse.id,
        {"code": code, "branch_id": str(branch_id)},
    )

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == "uq_warehouse_org_code":
            raise OrgCodeConflictError() from exc
        raise exc

    return warehouse


def handle_deactivate_warehouse(
    session: SASession,
    context: AuthorizationContext,
    *,
    warehouse_id: uuid.UUID,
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

    if warehouse.status == "inactive":
        return warehouse

    warehouse.status = "inactive"
    _audit(session, context, ORG_WAREHOUSE_DEACTIVATED, warehouse.id, {})
    session.commit()
    return warehouse


def handle_activate_warehouse(
    session: SASession,
    context: AuthorizationContext,
    *,
    warehouse_id: uuid.UUID,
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

    if warehouse.status == "active":
        return warehouse

    warehouse.status = "active"
    _audit(session, context, ORG_WAREHOUSE_ACTIVATED, warehouse.id, {})
    session.commit()
    return warehouse
