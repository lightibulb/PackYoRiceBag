"""Procurement HTTP edge (P3.1). Thin: parse, delegate, return typed schemas.

No route commits. No route imports infrastructure. Domain errors subclass
AppError and reach the central RFC 9457 handler untouched. org_id is
client-supplied but never trusted: require_permission verifies membership and
grants server-side; a foreign organization yields no authority.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.procurement.api import schemas
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application import queries
from pyrb.modules.procurement.application.commands import contracts, purchase_orders
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/procurement", tags=["procurement"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]


def _contract_response(view: queries.ContractView) -> schemas.ContractResponse:
    return schemas.ContractResponse(**view.__dict__)


def _contract_line_response(view: queries.ContractLineView) -> schemas.ContractLineResponse:
    return schemas.ContractLineResponse(**view.__dict__)


def _contract_detail_response(
    view: queries.ContractDetailView,
) -> schemas.ContractDetailResponse:
    return schemas.ContractDetailResponse(
        contract=_contract_response(view.contract),
        lines=[_contract_line_response(line) for line in view.lines],
    )


def _po_response(view: queries.PurchaseOrderView) -> schemas.PurchaseOrderResponse:
    return schemas.PurchaseOrderResponse(**view.__dict__)


def _po_line_response(view: queries.PurchaseOrderLineView) -> schemas.PurchaseOrderLineResponse:
    return schemas.PurchaseOrderLineResponse(**view.__dict__)


def _po_detail_response(
    view: queries.PurchaseOrderDetailView,
) -> schemas.PurchaseOrderDetailResponse:
    return schemas.PurchaseOrderDetailResponse(
        purchase_order=_po_response(view.purchase_order),
        lines=[_po_line_response(line) for line in view.lines],
    )


# --- Contracts -------------------------------------------------------------


@router.post("/contracts", response_model=schemas.ContractResponse, status_code=201)
def create_contract(
    body: schemas.ContractCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_CREATE))],
    idempotency_key: IdempotencyKey = None,
) -> schemas.ContractResponse:
    row = contracts.handle_create_contract(
        session,
        context,
        branch_id=body.branch_id,
        supplier_party_id=body.supplier_party_id,
        contract_date=body.contract_date,
        effective_date=body.effective_date,
        expiry_date=body.expiry_date,
        currency=body.currency,
        external_ref=body.external_ref,
        notes=body.notes,
        delivery_terms=body.delivery_terms,
        payment_terms=body.payment_terms,
        commercial_terms=body.commercial_terms,
        idempotency_key=idempotency_key,
    )
    return _contract_response(queries.contract_view(row))


@router.get("/contracts", response_model=list[schemas.ContractResponse])
def list_contracts(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_READ))],
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    contract_number: str | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ContractResponse]:
    views = queries.list_contracts(
        session,
        context.org_id,
        supplier_party_id=supplier_party_id,
        status=status,
        contract_number=contract_number,
        branch_id=branch_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_contract_response(view) for view in views]


@router.get("/contracts/{contract_id}", response_model=schemas.ContractDetailResponse)
def get_contract_detail(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_READ))],
) -> schemas.ContractDetailResponse:
    return _contract_detail_response(
        queries.get_contract_detail(session, contract_id, context.org_id)
    )


@router.patch("/contracts/{contract_id}", response_model=schemas.ContractResponse)
def update_contract(
    contract_id: uuid.UUID,
    body: schemas.ContractUpdateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_UPDATE))],
    expected_version: int | None = None,
) -> schemas.ContractResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = contracts.handle_update_contract(
        session,
        context,
        contract_id=contract_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _contract_response(queries.contract_view(row))


@router.post(
    "/contracts/{contract_id}/lines",
    response_model=schemas.ContractLineResponse,
    status_code=201,
)
def add_contract_line(
    contract_id: uuid.UUID,
    body: schemas.ContractLineCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_UPDATE))],
    expected_version: int | None = None,
) -> schemas.ContractLineResponse:
    line = contracts.handle_add_contract_line(
        session,
        context,
        contract_id=contract_id,
        product_id=body.product_id,
        product_variant_id=body.product_variant_id,
        contracted_quantity=body.contracted_quantity,
        unit_id=body.unit_id,
        price_basis_quantity=body.price_basis_quantity,
        price_basis_unit_id=body.price_basis_unit_id,
        unit_price=body.unit_price,
        quantity_tolerance_percent=body.quantity_tolerance_percent,
        delivery_window_start_date=body.delivery_window_start_date,
        delivery_window_end_date=body.delivery_window_end_date,
        commercial_notes=body.commercial_notes,
        expected_version=expected_version,
    )
    return _contract_line_response(
        queries.contract_line_view(line, allocated_quantity=Decimal("0"))
    )


@router.patch(
    "/contracts/{contract_id}/lines/{line_id}",
    response_model=schemas.ContractLineResponse,
)
def update_contract_line(
    contract_id: uuid.UUID,
    line_id: uuid.UUID,
    body: schemas.ContractLineUpdateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_UPDATE))],
    expected_version: int | None = None,
) -> schemas.ContractLineResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    line = contracts.handle_update_contract_line(
        session,
        context,
        contract_id=contract_id,
        line_id=line_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _contract_line_response(
        queries.contract_line_view(line, allocated_quantity=Decimal("0"))
    )


@router.delete(
    "/contracts/{contract_id}/lines/{line_id}",
    status_code=204,
)
def delete_contract_line(
    contract_id: uuid.UUID,
    line_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_UPDATE))],
    expected_version: int | None = None,
) -> None:
    contracts.handle_delete_contract_line(
        session,
        context,
        contract_id=contract_id,
        line_id=line_id,
        expected_version=expected_version,
    )


@router.post(
    "/contracts/{contract_id}/submit",
    response_model=schemas.ContractResponse,
)
def submit_contract(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_SUBMIT))],
) -> schemas.ContractResponse:
    row = contracts.handle_submit_contract(session, context, contract_id=contract_id)
    return _contract_response(queries.contract_view(row))


@router.post(
    "/contracts/{contract_id}/approve",
    response_model=schemas.ContractResponse,
)
def approve_contract(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_APPROVE))],
) -> schemas.ContractResponse:
    row = contracts.handle_approve_contract(session, context, contract_id=contract_id)
    return _contract_response(queries.contract_view(row))


@router.post(
    "/contracts/{contract_id}/amend",
    response_model=schemas.ContractResponse,
)
def amend_contract(
    contract_id: uuid.UUID,
    body: schemas.ContractAmendRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_AMEND))],
    expected_version: int | None = None,
) -> schemas.ContractResponse:
    changes = {
        name: getattr(body, name)
        for name in (
            "effective_date",
            "expiry_date",
            "notes",
            "delivery_terms",
            "payment_terms",
            "commercial_terms",
        )
        if name in body.model_fields_set
    }
    line_changes = (
        None
        if body.lines is None
        else [{name: getattr(item, name) for name in item.model_fields_set} for item in body.lines]
    )
    row = contracts.handle_amend_contract(
        session,
        context,
        contract_id=contract_id,
        reason=body.reason,
        changes=changes,
        line_changes=line_changes,
        expected_version=expected_version,
    )
    return _contract_response(queries.contract_view(row))


@router.post(
    "/contracts/{contract_id}/cancel",
    response_model=schemas.ContractResponse,
)
def cancel_contract(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_CANCEL))],
    body: schemas.ReasonRequest | None = None,
) -> schemas.ContractResponse:
    row = contracts.handle_cancel_contract(
        session,
        context,
        contract_id=contract_id,
        reason=None if body is None else body.reason,
    )
    return _contract_response(queries.contract_view(row))


@router.post(
    "/contracts/{contract_id}/close",
    response_model=schemas.ContractResponse,
)
def close_contract(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.CONTRACTS_CLOSE))],
    body: schemas.ReasonRequest | None = None,
) -> schemas.ContractResponse:
    row = contracts.handle_close_contract(
        session,
        context,
        contract_id=contract_id,
        reason=None if body is None else body.reason,
    )
    return _contract_response(queries.contract_view(row))


# --- Purchase orders -------------------------------------------------------


@router.post("/purchase-orders", response_model=schemas.PurchaseOrderResponse, status_code=201)
def create_purchase_order(
    body: schemas.PurchaseOrderCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_CREATE))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.PurchaseOrderResponse:
    row = purchase_orders.handle_create_purchase_order(
        session,
        context,
        branch_id=body.branch_id,
        supplier_party_id=body.supplier_party_id,
        contract_id=body.contract_id,
        order_date=body.order_date,
        expected_delivery_date=body.expected_delivery_date,
        delivery_window_start_date=body.delivery_window_start_date,
        delivery_window_end_date=body.delivery_window_end_date,
        currency=body.currency,
        external_ref=body.external_ref,
        notes=body.notes,
        delivery_terms=body.delivery_terms,
        payment_terms=body.payment_terms,
        commercial_terms=body.commercial_terms,
        idempotency_key=idempotency_key,
    )
    return _po_response(queries.purchase_order_view(row))


@router.get("/purchase-orders", response_model=list[schemas.PurchaseOrderResponse])
def list_purchase_orders(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_READ))
    ],
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    order_number: str | None = None,
    contract_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.PurchaseOrderResponse]:
    views = queries.list_purchase_orders(
        session,
        context.org_id,
        supplier_party_id=supplier_party_id,
        status=status,
        order_number=order_number,
        contract_id=contract_id,
        branch_id=branch_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_po_response(view) for view in views]


@router.get(
    "/purchase-orders/{po_id}",
    response_model=schemas.PurchaseOrderDetailResponse,
)
def get_purchase_order_detail(
    po_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_READ))
    ],
) -> schemas.PurchaseOrderDetailResponse:
    return _po_detail_response(queries.get_purchase_order_detail(session, po_id, context.org_id))


@router.patch(
    "/purchase-orders/{po_id}",
    response_model=schemas.PurchaseOrderResponse,
)
def update_purchase_order(
    po_id: uuid.UUID,
    body: schemas.PurchaseOrderUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_UPDATE))
    ],
    expected_version: int | None = None,
) -> schemas.PurchaseOrderResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = purchase_orders.handle_update_purchase_order(
        session,
        context,
        po_id=po_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _po_response(queries.purchase_order_view(row))


@router.post(
    "/purchase-orders/{po_id}/lines",
    response_model=schemas.PurchaseOrderLineResponse,
    status_code=201,
)
def add_purchase_order_line(
    po_id: uuid.UUID,
    body: schemas.PurchaseOrderLineCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_UPDATE))
    ],
    expected_version: int | None = None,
) -> schemas.PurchaseOrderLineResponse:
    line = purchase_orders.handle_add_purchase_order_line(
        session,
        context,
        po_id=po_id,
        product_id=body.product_id,
        product_variant_id=body.product_variant_id,
        contract_line_id=body.contract_line_id,
        ordered_quantity=body.ordered_quantity,
        unit_id=body.unit_id,
        price_basis_quantity=body.price_basis_quantity,
        price_basis_unit_id=body.price_basis_unit_id,
        unit_price=body.unit_price,
        expected_delivery_date=body.expected_delivery_date,
        commercial_terms=body.commercial_terms,
        expected_version=expected_version,
    )
    return _po_line_response(queries.purchase_order_line_view(line))


@router.patch(
    "/purchase-orders/{po_id}/lines/{line_id}",
    response_model=schemas.PurchaseOrderLineResponse,
)
def update_purchase_order_line(
    po_id: uuid.UUID,
    line_id: uuid.UUID,
    body: schemas.PurchaseOrderLineUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_UPDATE))
    ],
    expected_version: int | None = None,
) -> schemas.PurchaseOrderLineResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    line = purchase_orders.handle_update_purchase_order_line(
        session,
        context,
        po_id=po_id,
        line_id=line_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _po_line_response(queries.purchase_order_line_view(line))


@router.delete(
    "/purchase-orders/{po_id}/lines/{line_id}",
    status_code=204,
)
def delete_purchase_order_line(
    po_id: uuid.UUID,
    line_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_UPDATE))
    ],
    expected_version: int | None = None,
) -> None:
    purchase_orders.handle_delete_purchase_order_line(
        session,
        context,
        po_id=po_id,
        line_id=line_id,
        expected_version=expected_version,
    )


@router.post(
    "/purchase-orders/{po_id}/submit",
    response_model=schemas.PurchaseOrderResponse,
)
def submit_purchase_order(
    po_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_SUBMIT))
    ],
) -> schemas.PurchaseOrderResponse:
    row = purchase_orders.handle_submit_purchase_order(session, context, po_id=po_id)
    return _po_response(queries.purchase_order_view(row))


@router.post(
    "/purchase-orders/{po_id}/approve",
    response_model=schemas.PurchaseOrderResponse,
)
def approve_purchase_order(
    po_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_APPROVE))
    ],
) -> schemas.PurchaseOrderResponse:
    row = purchase_orders.handle_approve_purchase_order(session, context, po_id=po_id)
    return _po_response(queries.purchase_order_view(row))


@router.post(
    "/purchase-orders/{po_id}/issue",
    response_model=schemas.PurchaseOrderResponse,
)
def issue_purchase_order(
    po_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_ISSUE))
    ],
) -> schemas.PurchaseOrderResponse:
    row = purchase_orders.handle_issue_purchase_order(session, context, po_id=po_id)
    return _po_response(queries.purchase_order_view(row))


@router.post(
    "/purchase-orders/{po_id}/cancel",
    response_model=schemas.PurchaseOrderResponse,
)
def cancel_purchase_order(
    po_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PURCHASE_ORDERS_CANCEL))
    ],
    body: schemas.ReasonRequest | None = None,
) -> schemas.PurchaseOrderResponse:
    row = purchase_orders.handle_cancel_purchase_order(
        session,
        context,
        po_id=po_id,
        reason=None if body is None else body.reason,
    )
    return _po_response(queries.purchase_order_view(row))
