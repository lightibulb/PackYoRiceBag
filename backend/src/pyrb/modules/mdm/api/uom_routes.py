"""P2.3 HTTP edge.

Thin: parse, delegate, return typed views. No route commits, no route imports
infrastructure (P0.2 D6). Domain errors subclass AppError and reach the central
RFC 9457 handler untouched.

Authorization guards are INLINED in each function signature (P22-11): the AST
route-authorization gate cannot resolve module-level Annotated aliases.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.mdm.api import uom_schemas as schemas
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application import uom_queries as queries
from pyrb.modules.mdm.application.commands import (
    product_conversions,
    product_units,
    units,
)
from pyrb.modules.mdm.application.uom_errors import (
    ProductConversionNotFoundError,
    ProductUnitNotFoundError,
    UnitNotFoundError,
)
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/mdm", tags=["mdm"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/dimensions", response_model=list[schemas.DimensionResponse])
def list_dimensions(
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
) -> list[schemas.DimensionResponse]:
    return [schemas.DimensionResponse(**view.__dict__) for view in queries.list_dimensions()]


@router.get("/units", response_model=list[schemas.UnitResponse])
def list_units(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
    dimension_code: schemas.DimensionCode | None = None,
    is_active: bool | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.UnitResponse]:
    views = queries.list_units(
        session,
        context.org_id,
        dimension_code=dimension_code,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [schemas.UnitResponse(**view.__dict__) for view in views]


@router.post("/units", response_model=schemas.UnitResponse, status_code=201)
def create_unit(
    body: schemas.UnitCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_MANAGE)),
    ],
) -> schemas.UnitResponse:
    row = units.handle_create_unit(
        session,
        context,
        code=body.code,
        name=body.name,
        dimension_code=body.dimension_code,
        factor_to_canonical=body.factor_to_canonical,
        symbol=body.symbol,
    )
    return schemas.UnitResponse(**queries.unit_view(row).__dict__)


@router.post("/units/provision-standard", response_model=schemas.ProvisionResponse)
def provision_standard_units(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_MANAGE)),
    ],
) -> schemas.ProvisionResponse:
    created = units.handle_provision_standard_units(session, context)
    return schemas.ProvisionResponse(
        created_count=len(created),
        units=[schemas.UnitResponse(**queries.unit_view(row).__dict__) for row in created],
    )


@router.get("/units/{unit_id}", response_model=schemas.UnitResponse)
def get_unit_detail(
    unit_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
) -> schemas.UnitResponse:
    view = queries.get_unit(session, unit_id, context.org_id)
    if view is None:
        raise UnitNotFoundError()
    return schemas.UnitResponse(**view.__dict__)


@router.patch("/units/{unit_id}", response_model=schemas.UnitResponse)
def update_unit(
    unit_id: uuid.UUID,
    body: schemas.UnitUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_MANAGE)),
    ],
) -> schemas.UnitResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = units.handle_update_unit(session, context, unit_id=unit_id, changes=changes)
    return schemas.UnitResponse(**queries.unit_view(row).__dict__)


@router.post("/units/{unit_id}/deactivate", response_model=schemas.UnitResponse)
def deactivate_unit(
    unit_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_MANAGE)),
    ],
) -> schemas.UnitResponse:
    row = units.handle_set_unit_active(session, context, unit_id=unit_id, active=False)
    return schemas.UnitResponse(**queries.unit_view(row).__dict__)


@router.post("/units/{unit_id}/activate", response_model=schemas.UnitResponse)
def activate_unit(
    unit_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_MANAGE)),
    ],
) -> schemas.UnitResponse:
    row = units.handle_set_unit_active(session, context, unit_id=unit_id, active=True)
    return schemas.UnitResponse(**queries.unit_view(row).__dict__)


@router.get("/conversions", response_model=schemas.ConversionResponse)
def convert_units(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
    source_unit_id: uuid.UUID,
    target_unit_id: uuid.UUID,
    quantity: Annotated[Decimal, Query()],
) -> schemas.ConversionResponse:
    view = queries.convert_quantity(
        session,
        context.org_id,
        source_unit_id=source_unit_id,
        target_unit_id=target_unit_id,
        quantity=quantity,
    )
    return schemas.ConversionResponse(**view.__dict__)


@router.get(
    "/products/{product_id}/units",
    response_model=list[schemas.ProductUnitResponse],
)
def list_product_units(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ProductUnitResponse]:
    views = queries.list_product_units(
        session,
        context.org_id,
        product_id,
        limit=limit,
        offset=offset,
    )
    return [schemas.ProductUnitResponse(**view.__dict__) for view in views]


@router.post(
    "/products/{product_id}/units",
    response_model=schemas.ProductUnitResponse,
    status_code=201,
)
def assign_product_unit(
    product_id: uuid.UUID,
    body: schemas.ProductUnitAssignRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_UNITS_MANAGE)),
    ],
) -> schemas.ProductUnitResponse:
    row = product_units.handle_assign_product_unit(
        session,
        context,
        product_id=product_id,
        unit_id=body.unit_id,
    )
    view = queries.get_product_unit_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductUnitNotFoundError()
    return schemas.ProductUnitResponse(**view.__dict__)


@router.post(
    "/products/{product_id}/units/{assignment_id}/set-base",
    response_model=schemas.ProductUnitResponse,
)
def set_product_unit_base(
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_UNITS_MANAGE)),
    ],
) -> schemas.ProductUnitResponse:
    row = product_units.handle_set_base_unit(
        session,
        context,
        product_id=product_id,
        assignment_id=assignment_id,
    )
    view = queries.get_product_unit_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductUnitNotFoundError()
    return schemas.ProductUnitResponse(**view.__dict__)


@router.post(
    "/products/{product_id}/units/{assignment_id}/deactivate",
    response_model=schemas.ProductUnitResponse,
)
def deactivate_product_unit(
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_UNITS_MANAGE)),
    ],
) -> schemas.ProductUnitResponse:
    row = product_units.handle_set_product_unit_active(
        session,
        context,
        product_id=product_id,
        assignment_id=assignment_id,
        active=False,
    )
    view = queries.get_product_unit_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductUnitNotFoundError()
    return schemas.ProductUnitResponse(**view.__dict__)


@router.post(
    "/products/{product_id}/units/{assignment_id}/activate",
    response_model=schemas.ProductUnitResponse,
)
def activate_product_unit(
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_UNITS_MANAGE)),
    ],
) -> schemas.ProductUnitResponse:
    row = product_units.handle_set_product_unit_active(
        session,
        context,
        product_id=product_id,
        assignment_id=assignment_id,
        active=True,
    )
    view = queries.get_product_unit_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductUnitNotFoundError()
    return schemas.ProductUnitResponse(**view.__dict__)


@router.get(
    "/products/{product_id}/conversions",
    response_model=list[schemas.ProductConversionResponse],
)
def list_product_conversions(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.UNITS_READ)),
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ProductConversionResponse]:
    views = queries.list_product_conversions(
        session,
        context.org_id,
        product_id,
        limit=limit,
        offset=offset,
    )
    return [schemas.ProductConversionResponse(**view.__dict__) for view in views]


@router.post(
    "/products/{product_id}/conversions",
    response_model=schemas.ProductConversionResponse,
    status_code=201,
)
def create_product_conversion(
    product_id: uuid.UUID,
    body: schemas.ProductConversionCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_CONVERSIONS_MANAGE)),
    ],
) -> schemas.ProductConversionResponse:
    row = product_conversions.handle_create_product_conversion(
        session,
        context,
        product_id=product_id,
        from_unit_id=body.from_unit_id,
        to_unit_id=body.to_unit_id,
        factor=body.factor,
    )
    view = queries.get_product_conversion_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductConversionNotFoundError()
    return schemas.ProductConversionResponse(**view.__dict__)


@router.post(
    "/products/{product_id}/conversions/{conversion_id}/deactivate",
    response_model=schemas.ProductConversionResponse,
)
def deactivate_product_conversion(
    product_id: uuid.UUID,
    conversion_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_CONVERSIONS_MANAGE)),
    ],
) -> schemas.ProductConversionResponse:
    row = product_conversions.handle_set_product_conversion_active(
        session,
        context,
        product_id=product_id,
        conversion_id=conversion_id,
        active=False,
    )
    view = queries.get_product_conversion_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductConversionNotFoundError()
    return schemas.ProductConversionResponse(**view.__dict__)


@router.post(
    "/products/{product_id}/conversions/{conversion_id}/activate",
    response_model=schemas.ProductConversionResponse,
)
def activate_product_conversion(
    product_id: uuid.UUID,
    conversion_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PRODUCT_CONVERSIONS_MANAGE)),
    ],
) -> schemas.ProductConversionResponse:
    row = product_conversions.handle_set_product_conversion_active(
        session,
        context,
        product_id=product_id,
        conversion_id=conversion_id,
        active=True,
    )
    view = queries.get_product_conversion_view(
        session,
        context.org_id,
        product_id,
        row.id,
    )
    if view is None:
        raise ProductConversionNotFoundError()
    return schemas.ProductConversionResponse(**view.__dict__)
