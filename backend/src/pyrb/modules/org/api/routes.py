"""Org HTTP edge. Thin: parse, delegate, return typed schemas.

Batch K corrected the error contract. Starlette DOES dispatch HTTPException to the
central handler, so the old org README claim that it "bypassed" RFC 9457 was wrong.
The real defect was CODE LOSS: a domain 409 became platform.conflict, so a client
could not distinguish org.code_conflict from any other conflict. Domain errors now
propagate untouched and keep their stable codes.

No route commits. No route imports infrastructure. Cross-module imports use the IAM
facades only (ADR-026).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, PlatformContext
from pyrb.modules.iam.api import require_permission, require_platform_permission
from pyrb.modules.org.api import schemas
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application import queries
from pyrb.modules.org.application.commands import branches, organizations, warehouses
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/org", tags=["org"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


@router.get("/branches", response_model=list[schemas.BranchResponse])
def list_branches(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.BRANCHES_READ))],
) -> list[schemas.BranchResponse]:
    return [
        schemas.BranchResponse(**v.__dict__) for v in queries.list_branches(session, context.org_id)
    ]


@router.post("/branches", response_model=schemas.BranchResponse, status_code=201)
def create_branch(
    body: schemas.BranchCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.BRANCHES_CREATE))],
) -> schemas.BranchResponse:
    branch = branches.handle_create_branch(session, context, code=body.code, name=body.name)
    return schemas.BranchResponse(**queries.branch_view(branch).__dict__)


@router.post("/branches/{branch_id}/deactivate", response_model=schemas.BranchResponse)
def deactivate_branch(
    branch_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.BRANCHES_DEACTIVATE))
    ],
) -> schemas.BranchResponse:
    branch = branches.handle_deactivate_branch(session, context, branch_id=branch_id)
    return schemas.BranchResponse(**queries.branch_view(branch).__dict__)


@router.post("/branches/{branch_id}/activate", response_model=schemas.BranchResponse)
def activate_branch(
    branch_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.BRANCHES_UPDATE))],
) -> schemas.BranchResponse:
    branch = branches.handle_activate_branch(session, context, branch_id=branch_id)
    return schemas.BranchResponse(**queries.branch_view(branch).__dict__)


@router.get("/warehouses", response_model=list[schemas.WarehouseResponse])
def list_warehouses(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.WAREHOUSES_READ))],
    branch_id: Annotated[uuid.UUID | None, Query(description="Filter by branch.")] = None,
) -> list[schemas.WarehouseResponse]:
    views = queries.list_warehouses(session, context.org_id, branch_id)
    return [schemas.WarehouseResponse(**v.__dict__) for v in views]


@router.post("/warehouses", response_model=schemas.WarehouseResponse, status_code=201)
def create_warehouse(
    body: schemas.WarehouseCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.WAREHOUSES_CREATE))],
) -> schemas.WarehouseResponse:
    wh = warehouses.handle_create_warehouse(
        session, context, branch_id=body.branch_id, code=body.code, name=body.name
    )
    return schemas.WarehouseResponse(**queries.warehouse_view(wh).__dict__)


@router.post("/warehouses/{warehouse_id}/activate", response_model=schemas.WarehouseResponse)
def activate_warehouse(
    warehouse_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.WAREHOUSES_UPDATE))],
) -> schemas.WarehouseResponse:
    wh = warehouses.handle_activate_warehouse(session, context, warehouse_id=warehouse_id)
    return schemas.WarehouseResponse(**queries.warehouse_view(wh).__dict__)


@router.post("/warehouses/{warehouse_id}/deactivate", response_model=schemas.WarehouseResponse)
def deactivate_warehouse(
    warehouse_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WAREHOUSES_DEACTIVATE))
    ],
) -> schemas.WarehouseResponse:
    wh = warehouses.handle_deactivate_warehouse(session, context, warehouse_id=warehouse_id)
    return schemas.WarehouseResponse(**queries.warehouse_view(wh).__dict__)


@router.post(
    "/platform/organizations",
    response_model=schemas.OrganizationProvisionResponse,
    status_code=201,
)
def provision_organization(
    body: schemas.OrganizationProvisionRequest,
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(perms.PLATFORM_ORGANIZATIONS_CREATE)),
    ],
) -> schemas.OrganizationProvisionResponse:
    org = organizations.handle_provision_organization(
        session,
        context,
        code=body.code,
        name=body.name,
        admin_login_identity=body.admin_login_identity,
        admin_password=body.admin_password,
        admin_display_name=body.admin_display_name,
    )
    return schemas.OrganizationProvisionResponse(
        id=org.id, code=org.code, name=org.name, status=org.status
    )
