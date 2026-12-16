"""P2.4 HTTP edge. Thin: parse, delegate, return typed views. No route commits,
no route imports infrastructure (P0.2 D6). Domain errors subclass AppError and
reach the central RFC 9457 handler untouched.

Authorization guards are INLINED in every signature (P22-11): the AST
route-authorization gate cannot resolve module-level Annotated aliases.
Warehouse listing/detail are NOT duplicated: reuse the P1.3 org endpoints.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.org.api import location_schemas as schemas
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application import location_queries as queries
from pyrb.modules.org.application.commands import locations
from pyrb.modules.org.application.errors import LocationNotFoundError
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/org", tags=["org"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _response(view: queries.LocationView) -> schemas.LocationResponse:
    return schemas.LocationResponse(**view.__dict__)


def _location_response(
    session: SASession, context: AuthorizationContext, location_id: uuid.UUID
) -> schemas.LocationResponse:
    """Re-read after a command so effective_status is authoritative (P2R-F10).

    A command result carries only the row's own status; deriving usability from
    it would report 'active' for a location whose warehouse is inactive.
    """
    view = queries.get_location(session, location_id, context.org_id)
    if view is None:
        raise LocationNotFoundError()
    return _response(view)


@router.get(
    "/warehouses/{warehouse_id}/locations",
    response_model=list[schemas.LocationResponse],
)
def list_warehouse_locations(
    warehouse_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_READ))],
    q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    location_type: schemas.LocationType | None = None,
    purpose: schemas.LocationPurpose | None = None,
    status: schemas.StatusFilter | None = None,
    parent_id: uuid.UUID | None = None,
    roots_only: bool = False,
    sort_by: schemas.SortField = "code",
    order: schemas.SortOrder = "asc",
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.LocationResponse]:
    views = queries.list_locations(
        session,
        context.org_id,
        warehouse_id,
        q=q,
        location_type=location_type,
        purpose=purpose,
        status=status,
        parent_id=parent_id,
        roots_only=roots_only,
        sort_by=sort_by,
        descending=order == "desc",
        limit=limit,
        offset=offset,
    )
    return [_response(view) for view in views]


@router.post(
    "/warehouses/{warehouse_id}/locations",
    response_model=schemas.LocationResponse,
    status_code=201,
)
def create_storage_location(
    warehouse_id: uuid.UUID,
    body: schemas.LocationCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_CREATE))],
) -> schemas.LocationResponse:
    row = locations.handle_create_location(
        session,
        context,
        warehouse_id=warehouse_id,
        code=body.code,
        name=body.name,
        location_type=body.location_type,
        purpose=body.purpose,
        parent_id=body.parent_id,
        floor_level=body.floor_level,
    )
    return _location_response(session, context, row.id)


@router.get("/locations/{location_id}", response_model=schemas.LocationResponse)
def get_storage_location(
    location_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_READ))],
) -> schemas.LocationResponse:
    view = queries.get_location(session, location_id, context.org_id)
    if view is None:
        raise LocationNotFoundError()
    return _response(view)


@router.patch("/locations/{location_id}", response_model=schemas.LocationResponse)
def update_storage_location(
    location_id: uuid.UUID,
    body: schemas.LocationUpdateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_UPDATE))],
) -> schemas.LocationResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = locations.handle_update_location(
        session, context, location_id=location_id, changes=changes
    )
    return _location_response(session, context, row.id)


@router.post("/locations/{location_id}/reparent", response_model=schemas.LocationResponse)
def reparent_storage_location(
    location_id: uuid.UUID,
    body: schemas.LocationReparentRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_REPARENT))],
) -> schemas.LocationResponse:
    row = locations.handle_reparent_location(
        session, context, location_id=location_id, parent_id=body.parent_id
    )
    return _location_response(session, context, row.id)


@router.post("/locations/{location_id}/deactivate", response_model=schemas.LocationResponse)
def deactivate_storage_location(
    location_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.LOCATIONS_DEACTIVATE))
    ],
) -> schemas.LocationResponse:
    row = locations.handle_set_location_active(
        session, context, location_id=location_id, active=False
    )
    return _location_response(session, context, row.id)


@router.post("/locations/{location_id}/activate", response_model=schemas.LocationResponse)
def activate_storage_location(
    location_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_UPDATE))],
) -> schemas.LocationResponse:
    row = locations.handle_set_location_active(
        session, context, location_id=location_id, active=True
    )
    return _location_response(session, context, row.id)


@router.get(
    "/locations/{location_id}/ancestors",
    response_model=list[schemas.LocationResponse],
)
def get_storage_location_ancestors(
    location_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_READ))],
) -> list[schemas.LocationResponse]:
    views = queries.get_ancestors(session, context.org_id, location_id)
    return [_response(view) for view in views]


@router.get(
    "/locations/{location_id}/subtree",
    response_model=list[schemas.LocationNodeResponse],
)
def get_storage_location_subtree(
    location_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.LOCATIONS_READ))],
) -> list[schemas.LocationNodeResponse]:
    nodes = queries.get_subtree(session, context.org_id, location_id)
    return [
        schemas.LocationNodeResponse(location=_response(node.location), depth=node.depth)
        for node in nodes
    ]
