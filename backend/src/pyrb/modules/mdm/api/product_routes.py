"""P2.2 HTTP edge. Thin: parse, delegate, return typed views. No route commits,
no route imports infrastructure (P0.2 D6). Domain errors subclass AppError and
reach the central RFC 9457 handler untouched. org_id is client-supplied but NEVER
trusted: require_permission verifies membership and grants server-side.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.mdm.api import product_schemas as schemas
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application import product_queries as queries
from pyrb.modules.mdm.application.commands import attributes, categories, products, variants
from pyrb.modules.mdm.application.product_errors import (
    AttributeNotFoundError,
    CategoryNotFoundError,
    ProductNotFoundError,
    VariantNotFoundError,
)
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/mdm", tags=["mdm"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]
ReadCtx = Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))]


def _product(view: queries.ProductView) -> schemas.ProductResponse:
    return schemas.ProductResponse(**view.__dict__)


def _category(view: queries.ProductCategoryView) -> schemas.CategoryResponse:
    return schemas.CategoryResponse(**view.__dict__)


def _attribute(view: queries.ProductAttributeView) -> schemas.AttributeResponse:
    data = dict(view.__dict__)
    data["options"] = (
        None if view.options is None else [schemas.OptionResponse(**o) for o in view.options]
    )
    return schemas.AttributeResponse(**data)


def _variant(view: queries.ProductVariantView) -> schemas.VariantResponse:
    return schemas.VariantResponse(**view.__dict__)


def _assignments(
    items: list[schemas.VariantAssignmentRequest] | None,
) -> list[dict[str, object]]:
    if items is None:
        return []
    return [{"attribute_id": i.attribute_id, "value": i.value} for i in items]


# --- categories -------------------------------------------------------------
@router.get("/product-categories", response_model=list[schemas.CategoryResponse])
def list_product_categories(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
    status: schemas.ProductStatusFilter | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.CategoryResponse]:
    return [
        _category(v)
        for v in queries.list_categories(
            session, context.org_id, status=status, limit=limit, offset=offset
        )
    ]


@router.post("/product-categories", response_model=schemas.CategoryResponse, status_code=201)
def create_product_category(
    body: schemas.CategoryCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_CATEGORIES_MANAGE))
    ],
) -> schemas.CategoryResponse:
    row = categories.handle_create_category(
        session, context, code=body.code, name=body.name, parent_id=body.parent_id
    )
    return _category(queries.category_view(row))


@router.get("/product-categories/{category_id}", response_model=schemas.CategoryDetailResponse)
def get_product_category(
    category_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
) -> schemas.CategoryDetailResponse:
    view = queries.get_category(session, category_id, context.org_id)
    if view is None:
        raise CategoryNotFoundError()
    ancestors = queries.category_ancestors(session, category_id, context.org_id)
    return schemas.CategoryDetailResponse(
        category=_category(view), ancestors=[_category(a) for a in ancestors]
    )


@router.patch("/product-categories/{category_id}", response_model=schemas.CategoryResponse)
def update_product_category(
    category_id: uuid.UUID,
    body: schemas.CategoryUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_CATEGORIES_MANAGE))
    ],
) -> schemas.CategoryResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = categories.handle_update_category(
        session, context, category_id=category_id, changes=changes
    )
    return _category(queries.category_view(row))


@router.post(
    "/product-categories/{category_id}/deactivate", response_model=schemas.CategoryResponse
)
def deactivate_product_category(
    category_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_CATEGORIES_MANAGE))
    ],
) -> schemas.CategoryResponse:
    row = categories.handle_set_category_active(
        session, context, category_id=category_id, active=False
    )
    return _category(queries.category_view(row))


@router.post("/product-categories/{category_id}/activate", response_model=schemas.CategoryResponse)
def activate_product_category(
    category_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_CATEGORIES_MANAGE))
    ],
) -> schemas.CategoryResponse:
    row = categories.handle_set_category_active(
        session, context, category_id=category_id, active=True
    )
    return _category(queries.category_view(row))


# --- attributes -------------------------------------------------------------
@router.get("/product-attributes", response_model=list[schemas.AttributeResponse])
def list_product_attributes(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
    is_active: bool | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.AttributeResponse]:
    return [
        _attribute(v)
        for v in queries.list_attributes(
            session, context.org_id, is_active=is_active, limit=limit, offset=offset
        )
    ]


@router.post("/product-attributes", response_model=schemas.AttributeResponse, status_code=201)
def create_product_attribute(
    body: schemas.AttributeCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_ATTRIBUTES_MANAGE))
    ],
) -> schemas.AttributeResponse:
    row = attributes.handle_create_attribute(
        session,
        context,
        code=body.code,
        name=body.name,
        value_type=body.value_type,
        is_variant_defining=body.is_variant_defining,
        options=None if body.options is None else [o.model_dump() for o in body.options],
        min_value=body.min_value,
        max_value=body.max_value,
    )
    return _attribute(queries.attribute_view(row))


@router.get("/product-attributes/{attribute_id}", response_model=schemas.AttributeResponse)
def get_product_attribute(
    attribute_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
) -> schemas.AttributeResponse:
    view = queries.get_attribute(session, attribute_id, context.org_id)
    if view is None:
        raise AttributeNotFoundError()
    return _attribute(view)


@router.patch("/product-attributes/{attribute_id}", response_model=schemas.AttributeResponse)
def update_product_attribute(
    attribute_id: uuid.UUID,
    body: schemas.AttributeUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_ATTRIBUTES_MANAGE))
    ],
) -> schemas.AttributeResponse:
    changes: dict[str, object] = {}
    for name in body.model_fields_set:
        if name == "options":
            changes["options"] = (
                None if body.options is None else [o.model_dump() for o in body.options]
            )
        else:
            changes[name] = getattr(body, name)
    row = attributes.handle_update_attribute(
        session, context, attribute_id=attribute_id, changes=changes
    )
    return _attribute(queries.attribute_view(row))


@router.post(
    "/product-attributes/{attribute_id}/deactivate", response_model=schemas.AttributeResponse
)
def deactivate_product_attribute(
    attribute_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_ATTRIBUTES_MANAGE))
    ],
) -> schemas.AttributeResponse:
    row = attributes.handle_set_attribute_active(
        session, context, attribute_id=attribute_id, active=False
    )
    return _attribute(queries.attribute_view(row))


@router.post(
    "/product-attributes/{attribute_id}/activate", response_model=schemas.AttributeResponse
)
def activate_product_attribute(
    attribute_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_ATTRIBUTES_MANAGE))
    ],
) -> schemas.AttributeResponse:
    row = attributes.handle_set_attribute_active(
        session, context, attribute_id=attribute_id, active=True
    )
    return _attribute(queries.attribute_view(row))


# --- products ---------------------------------------------------------------
@router.get("/products", response_model=list[schemas.ProductResponse])
def list_products(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
    q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    product_type: schemas.ProductType | None = None,
    category_id: uuid.UUID | None = None,
    status: schemas.ProductStatusFilter | None = None,
    sort_by: schemas.ProductSortField = "code",
    order: schemas.SortOrder = "asc",
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ProductResponse]:
    return [
        _product(v)
        for v in queries.list_products(
            session,
            context.org_id,
            q=q,
            product_type=product_type,
            category_id=category_id,
            status=status,
            sort_by=sort_by,
            descending=order == "desc",
            limit=limit,
            offset=offset,
        )
    ]


@router.post("/products", response_model=schemas.ProductCreateResponse, status_code=201)
def create_product(
    body: schemas.ProductCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_CREATE))],
) -> schemas.ProductCreateResponse:
    row, warnings = products.handle_create_product(
        session,
        context,
        code=body.code,
        name=body.name,
        product_type=body.product_type,
        description=body.description,
        category_id=body.category_id,
        brand_name=body.brand_name,
        barcode=body.barcode,
        external_ref=body.external_ref,
    )
    return schemas.ProductCreateResponse(
        product=_product(queries.product_view(row)),
        duplicate_warnings=[
            schemas.ProductDuplicateWarningResponse(**w.__dict__) for w in warnings
        ],
    )


@router.get("/products/{product_id}", response_model=schemas.ProductDetailResponse)
def get_product_detail(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
) -> schemas.ProductDetailResponse:
    view = queries.get_product(session, product_id, context.org_id)
    if view is None:
        raise ProductNotFoundError()
    category = (
        None
        if view.category_id is None
        else queries.get_category(session, view.category_id, context.org_id)
    )
    return schemas.ProductDetailResponse(
        product=_product(view), category=None if category is None else _category(category)
    )


@router.patch("/products/{product_id}", response_model=schemas.ProductResponse)
def update_product(
    product_id: uuid.UUID,
    body: schemas.ProductUpdateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_UPDATE))],
) -> schemas.ProductResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = products.handle_update_product(session, context, product_id=product_id, changes=changes)
    return _product(queries.product_view(row))


@router.post("/products/{product_id}/deactivate", response_model=schemas.ProductResponse)
def deactivate_product(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCTS_DEACTIVATE))
    ],
) -> schemas.ProductResponse:
    row = products.handle_set_product_active(session, context, product_id=product_id, active=False)
    return _product(queries.product_view(row))


@router.post("/products/{product_id}/activate", response_model=schemas.ProductResponse)
def activate_product(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_UPDATE))],
) -> schemas.ProductResponse:
    row = products.handle_set_product_active(session, context, product_id=product_id, active=True)
    return _product(queries.product_view(row))


# --- variants ---------------------------------------------------------------
@router.get("/products/{product_id}/variants", response_model=list[schemas.VariantResponse])
def list_product_variants(
    product_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.VariantResponse]:
    return [
        _variant(v)
        for v in queries.list_variants(
            session, context.org_id, product_id, limit=limit, offset=offset
        )
    ]


@router.post(
    "/products/{product_id}/variants", response_model=schemas.VariantResponse, status_code=201
)
def create_product_variant(
    product_id: uuid.UUID,
    body: schemas.VariantCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_VARIANTS_MANAGE))
    ],
) -> schemas.VariantResponse:
    row = variants.handle_create_variant(
        session,
        context,
        product_id=product_id,
        code=body.code,
        name=body.name,
        attributes=_assignments(body.attributes),
    )
    return _variant(queries.variant_view(row))


@router.get(
    "/products/{product_id}/variants/{variant_id}", response_model=schemas.VariantDetailResponse
)
def get_product_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PRODUCTS_READ))],
) -> schemas.VariantDetailResponse:
    match = queries.get_variant(session, context.org_id, product_id, variant_id)
    if match is None:
        raise VariantNotFoundError()
    values = queries.variant_attributes(session, context.org_id, product_id, variant_id)
    return schemas.VariantDetailResponse(
        variant=_variant(match),
        attributes=[schemas.VariantAttributeResponse(**v.__dict__) for v in values],
    )


@router.patch(
    "/products/{product_id}/variants/{variant_id}", response_model=schemas.VariantResponse
)
def update_product_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    body: schemas.VariantUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_VARIANTS_MANAGE))
    ],
) -> schemas.VariantResponse:
    changes: dict[str, object] = {}
    for name in body.model_fields_set:
        if name == "attributes":
            changes["attributes"] = _assignments(body.attributes)
        else:
            changes[name] = getattr(body, name)
    row = variants.handle_update_variant(
        session, context, product_id=product_id, variant_id=variant_id, changes=changes
    )
    return _variant(queries.variant_view(row))


@router.post(
    "/products/{product_id}/variants/{variant_id}/deactivate",
    response_model=schemas.VariantResponse,
)
def deactivate_product_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_VARIANTS_MANAGE))
    ],
) -> schemas.VariantResponse:
    row = variants.handle_set_variant_active(
        session, context, product_id=product_id, variant_id=variant_id, active=False
    )
    return _variant(queries.variant_view(row))


@router.post(
    "/products/{product_id}/variants/{variant_id}/activate",
    response_model=schemas.VariantResponse,
)
def activate_product_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PRODUCT_VARIANTS_MANAGE))
    ],
) -> schemas.VariantResponse:
    row = variants.handle_set_variant_active(
        session, context, product_id=product_id, variant_id=variant_id, active=True
    )
    return _variant(queries.variant_view(row))
