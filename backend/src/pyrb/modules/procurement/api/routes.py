"""Procurement HTTP edge (P3.1). Thin: parse, delegate, return typed schemas.

No route commits. No route imports infrastructure. Domain errors subclass
AppError and reach the central RFC 9457 handler untouched. org_id is
client-supplied but never trusted: require_permission verifies membership and
grants server-side; a foreign organization yields no authority.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_any_permission, require_permission
from pyrb.modules.procurement.api import schemas
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application import (
    quality_queries,
    queries,
    receipt_queries,
    reconciliation_queries,
)
from pyrb.modules.procurement.application.commands import (
    contracts,
    gate_entries,
    purchase_orders,
    quality_inspections,
    quality_specifications,
    receipts,
    reconciliations,
    stations,
    tickets,
)
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/procurement", tags=["procurement"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]
Statuses = Annotated[list[str] | None, Query()]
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


def _receipt_response(view: receipt_queries.PurchaseReceiptView) -> schemas.PurchaseReceiptResponse:
    data = dict(view.__dict__)
    data["inventory_movements"] = [
        schemas.PurchaseReceiptMovementResponse(**movement.__dict__)
        for movement in view.inventory_movements
    ]
    return schemas.PurchaseReceiptResponse(**data)


def _reconciliation_response(
    view: reconciliation_queries.ReconciliationView,
) -> schemas.ReconciliationResponse:
    return schemas.ReconciliationResponse(**view.__dict__)


def _reconciliation_calculation_response(
    view: reconciliation_queries.ReconciliationCalculationView,
) -> schemas.ReconciliationCalculationResponse:
    return schemas.ReconciliationCalculationResponse(**view.__dict__)


def _reconciliation_line_response(
    view: reconciliation_queries.ReconciliationLineView,
) -> schemas.ReconciliationLineResponse:
    data = dict(view.__dict__)
    data["discrepancy_summary"] = schemas.ReconciliationLineDiscrepancySummaryResponse(
        **view.discrepancy_summary.__dict__
    )
    return schemas.ReconciliationLineResponse(**data)


def _reconciliation_receipt_response(
    view: reconciliation_queries.ReconciliationReceiptView,
) -> schemas.ReconciliationReceiptResponse:
    return schemas.ReconciliationReceiptResponse(**view.__dict__)


def _reconciliation_adjustment_response(
    view: reconciliation_queries.ReconciliationAdjustmentView,
) -> schemas.ReconciliationAdjustmentResponse:
    return schemas.ReconciliationAdjustmentResponse(**view.__dict__)


def _reconciliation_discrepancy_response(
    view: reconciliation_queries.ReconciliationDiscrepancyView,
) -> schemas.ReconciliationDiscrepancyResponse:
    return schemas.ReconciliationDiscrepancyResponse(**view.__dict__)


def _settlement_preparation_response(
    view: reconciliation_queries.SettlementPreparationView,
) -> schemas.SettlementPreparationResponse:
    return schemas.SettlementPreparationResponse(**view.__dict__)


def _reconciliation_breakdown_response(
    view: reconciliation_queries.ReconciliationBreakdownView,
) -> schemas.ReconciliationBreakdownResponse:
    return schemas.ReconciliationBreakdownResponse(
        reconciliation=_reconciliation_response(view.reconciliation),
        calculation=_reconciliation_calculation_response(view.calculation),
        lines=[_reconciliation_line_response(line) for line in view.lines],
        receipts=[_reconciliation_receipt_response(item) for item in view.receipts],
        adjustments=[_reconciliation_adjustment_response(item) for item in view.adjustments],
        discrepancies=[_reconciliation_discrepancy_response(item) for item in view.discrepancies],
        settlement_preparations=[
            _settlement_preparation_response(item) for item in view.settlement_preparations
        ],
    )


def _supplier_summary_response(
    view: reconciliation_queries.SupplierReconciliationSummaryView,
) -> schemas.SupplierReconciliationSummaryResponse:
    return schemas.SupplierReconciliationSummaryResponse(
        supplier_party_id=view.supplier_party_id,
        branch_id=view.branch_id,
        currencies=[
            schemas.SupplierReconciliationCurrencySummaryResponse(**item.__dict__)
            for item in view.currencies
        ],
        contracts=[
            schemas.SupplierContractSummaryResponse(
                **{
                    **item.__dict__,
                    "reconciliation_ids": list(item.reconciliation_ids),
                    "settlement_preparation_ids": list(item.settlement_preparation_ids),
                }
            )
            for item in view.contracts
        ],
        purchase_orders=[
            schemas.SupplierPurchaseOrderSummaryResponse(
                **{
                    **item.__dict__,
                    "reconciliation_ids": list(item.reconciliation_ids),
                    "settlement_preparation_ids": list(item.settlement_preparation_ids),
                }
            )
            for item in view.purchase_orders
        ],
        reconciliations=[
            schemas.SupplierReconciliationItemResponse(
                **{
                    **item.__dict__,
                    "settlement_preparation_ids": list(item.settlement_preparation_ids),
                    "contract_line_ids": list(item.contract_line_ids),
                    "purchase_order_line_ids": list(item.purchase_order_line_ids),
                    "receipt_ids": list(item.receipt_ids),
                    "gate_entry_ids": list(item.gate_entry_ids),
                    "weighbridge_ticket_ids": list(item.weighbridge_ticket_ids),
                    "quality_inspection_ids": list(item.quality_inspection_ids),
                    "quality_decision_ids": list(item.quality_decision_ids),
                    "quality_evaluation_ids": list(item.quality_evaluation_ids),
                    "specification_ids": list(item.specification_ids),
                    "discrepancy_ids": list(item.discrepancy_ids),
                }
            )
            for item in view.reconciliations
        ],
        settlement_preparations=[
            schemas.SupplierSettlementPreparationItemResponse(**item.__dict__)
            for item in view.settlement_preparations
        ],
        actual_payments_amount=view.actual_payments_amount,
        actual_payments_status=view.actual_payments_status,
    )


def _contract_reconciliation_summary_response(
    view: reconciliation_queries.ContractReconciliationSummaryView,
) -> schemas.ContractReconciliationSummaryResponse:
    return schemas.ContractReconciliationSummaryResponse(
        contract_id=view.contract_id,
        contract_number=view.contract_number,
        branch_id=view.branch_id,
        supplier_party_id=view.supplier_party_id,
        currency=view.currency,
        status=view.status,
        draft_reconciliation_count=view.draft_reconciliation_count,
        draft_reconciliation_amount=view.draft_reconciliation_amount,
        approved_reconciliation_count=view.approved_reconciliation_count,
        approved_reconciliation_amount=view.approved_reconciliation_amount,
        prepared_settlement_count=view.prepared_settlement_count,
        prepared_settlement_amount=view.prepared_settlement_amount,
        actual_payments_amount=view.actual_payments_amount,
        actual_payments_status=view.actual_payments_status,
        lines=[
            schemas.ContractReconciliationLineSummaryResponse(
                **{
                    **item.__dict__,
                    "purchase_order_line_ids": list(item.purchase_order_line_ids),
                    "reconciliation_ids": list(item.reconciliation_ids),
                }
            )
            for item in view.lines
        ],
        reconciliations=[
            schemas.ContractReconciliationItemResponse(
                **{
                    **item.__dict__,
                    "settlement_preparation_ids": list(item.settlement_preparation_ids),
                }
            )
            for item in view.reconciliations
        ],
        discrepancies=schemas.ContractReconciliationDiscrepancySummaryResponse(
            **view.discrepancies.__dict__
        ),
        settlement_preparation_ids=list(view.settlement_preparation_ids),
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


# --- P3.2: weighbridge stations -------------------------------------------


def _station_response(view: queries.WeighbridgeStationView) -> schemas.StationResponse:
    return schemas.StationResponse(**view.__dict__)


def _gate_entry_response(view: queries.GateEntryView) -> schemas.GateEntryResponse:
    return schemas.GateEntryResponse(**view.__dict__)


def _ticket_response(view: queries.WeighbridgeTicketView) -> schemas.TicketResponse:
    data = dict(view.__dict__)
    for field in (
        "loaded_weight_canonical",
        "empty_weight_canonical",
        "net_load_weight",
    ):
        value = getattr(view, field)
        if value is not None:
            data[field] = format(value, "f")
    return schemas.TicketResponse(**data)


def _measurement_response(view: queries.WeighmentEventView) -> schemas.MeasurementResponse:
    data = dict(view.__dict__)
    data["weight_value"] = format(view.weight_value, "f")
    data["unit_factor_snapshot"] = format(view.unit_factor_snapshot, "f")
    data["canonical_weight"] = format(view.canonical_weight, "f")
    return schemas.MeasurementResponse(**data)


@router.post(
    "/weighbridge-stations",
    response_model=schemas.StationResponse,
    status_code=201,
)
def create_station(
    body: schemas.StationCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_MANAGE))
    ],
) -> schemas.StationResponse:
    row = stations.handle_create_station(
        session,
        context,
        branch_id=body.branch_id,
        code=body.code,
        name=body.name,
    )
    return _station_response(queries.station_view(row))


@router.get("/weighbridge-stations", response_model=list[schemas.StationResponse])
def list_stations(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_READ))
    ],
    branch_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    code: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.StationResponse]:
    views = queries.list_stations(
        session,
        context.org_id,
        branch_id=branch_id,
        is_active=is_active,
        code=code,
        limit=limit,
        offset=offset,
    )
    return [_station_response(view) for view in views]


@router.get(
    "/weighbridge-stations/{station_id}",
    response_model=schemas.StationResponse,
)
def get_station(
    station_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_READ))
    ],
) -> schemas.StationResponse:
    return _station_response(queries.get_station(session, station_id, context.org_id))


@router.patch(
    "/weighbridge-stations/{station_id}",
    response_model=schemas.StationResponse,
)
def update_station(
    station_id: uuid.UUID,
    body: schemas.StationUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_MANAGE))
    ],
) -> schemas.StationResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = stations.handle_update_station(session, context, station_id=station_id, changes=changes)
    return _station_response(queries.station_view(row))


@router.post(
    "/weighbridge-stations/{station_id}/activate",
    response_model=schemas.StationResponse,
)
def activate_station(
    station_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_MANAGE))
    ],
) -> schemas.StationResponse:
    row = stations.handle_set_station_active(session, context, station_id=station_id, active=True)
    return _station_response(queries.station_view(row))


@router.post(
    "/weighbridge-stations/{station_id}/deactivate",
    response_model=schemas.StationResponse,
)
def deactivate_station(
    station_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_STATIONS_MANAGE))
    ],
) -> schemas.StationResponse:
    row = stations.handle_set_station_active(session, context, station_id=station_id, active=False)
    return _station_response(queries.station_view(row))


# --- P3.2: gate entries -----------------------------------------------------


@router.post(
    "/gate-entries",
    response_model=schemas.GateEntryResponse,
    status_code=201,
)
def register_gate_entry(
    body: schemas.GateEntryRegisterRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_REGISTER))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.GateEntryResponse:
    row = gate_entries.handle_register_gate_entry(
        session,
        context,
        branch_id=body.branch_id,
        vehicle_registration=body.vehicle_registration,
        vehicle_type=body.vehicle_type,
        trailer_registration=body.trailer_registration,
        transporter_party_id=body.transporter_party_id,
        supplier_party_id=body.supplier_party_id,
        contract_id=body.contract_id,
        purchase_order_id=body.purchase_order_id,
        purchase_order_line_id=body.purchase_order_line_id,
        expected_product_id=body.expected_product_id,
        expected_product_variant_id=body.expected_product_variant_id,
        entry_purpose=body.entry_purpose,
        remarks=body.remarks,
        idempotency_key=idempotency_key,
    )
    return _gate_entry_response(queries.gate_entry_view(row))


@router.get("/gate-entries", response_model=list[schemas.GateEntryResponse])
def list_gate_entries(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_READ))],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    transporter_party_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    gate_entry_number: str | None = None,
    vehicle_registration_normalized: str | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    arrival_from: datetime | None = None,
    arrival_to: datetime | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.GateEntryResponse]:
    views = queries.list_gate_entries(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        transporter_party_id=transporter_party_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        gate_entry_number=gate_entry_number,
        vehicle_registration_normalized=vehicle_registration_normalized,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        arrival_from=arrival_from,
        arrival_to=arrival_to,
        limit=limit,
        offset=offset,
    )
    return [_gate_entry_response(view) for view in views]


# Static paths MUST be declared before /gate-entries/{gate_entry_id}.
@router.get("/gate-entries/incomplete", response_model=list[schemas.GateEntryResponse])
def list_incomplete_gate_entries(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.OPERATIONS_READ))],
    branch_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.GateEntryResponse]:
    views = queries.list_incomplete_gate_entries(
        session, context.org_id, branch_id=branch_id, limit=limit, offset=offset
    )
    return [_gate_entry_response(view) for view in views]


@router.get(
    "/gate-entries/{gate_entry_id}/detail",
    response_model=schemas.GateEntryDetailResponse,
)
def get_gate_entry_detail(
    gate_entry_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_READ))],
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.GateEntryDetailResponse:
    detail = queries.get_gate_entry_detail(
        session,
        gate_entry_id,
        context.org_id,
        measurement_limit=limit,
        measurement_offset=offset,
    )
    return schemas.GateEntryDetailResponse(
        gate_entry=_gate_entry_response(detail.gate_entry),
        ticket=None if detail.ticket is None else _ticket_response(detail.ticket),
        measurements=[_measurement_response(m) for m in detail.measurements],
    )


@router.get(
    "/gate-entries/{gate_entry_id}",
    response_model=schemas.GateEntryResponse,
)
def get_gate_entry(
    gate_entry_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_READ))],
) -> schemas.GateEntryResponse:
    return _gate_entry_response(queries.get_gate_entry(session, gate_entry_id, context.org_id))


@router.patch(
    "/gate-entries/{gate_entry_id}",
    response_model=schemas.GateEntryResponse,
)
def update_gate_entry(
    gate_entry_id: uuid.UUID,
    body: schemas.GateEntryUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_REGISTER))
    ],
    expected_version: int | None = None,
) -> schemas.GateEntryResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = gate_entries.handle_update_gate_entry(
        session,
        context,
        gate_entry_id=gate_entry_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _gate_entry_response(queries.gate_entry_view(row))


@router.post(
    "/gate-entries/{gate_entry_id}/cancel",
    response_model=schemas.GateEntryResponse,
)
def cancel_gate_entry(
    gate_entry_id: uuid.UUID,
    body: schemas.GateEntryCancelRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_REGISTER))
    ],
    expected_version: int | None = None,
) -> schemas.GateEntryResponse:
    row = gate_entries.handle_cancel_gate_entry(
        session,
        context,
        gate_entry_id=gate_entry_id,
        reason=body.reason,
        expected_version=expected_version,
    )
    return _gate_entry_response(queries.gate_entry_view(row))


@router.post(
    "/gate-entries/{gate_entry_id}/depart",
    response_model=schemas.GateEntryResponse,
)
def depart_gate_entry(
    gate_entry_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.GATE_ENTRIES_DEPART))
    ],
    idempotency_key: IdempotencyKey = None,
    expected_version: int | None = None,
) -> schemas.GateEntryResponse:
    row = gate_entries.handle_depart_gate_entry(
        session,
        context,
        gate_entry_id=gate_entry_id,
        idempotency_key=idempotency_key,
        expected_version=expected_version,
    )
    return _gate_entry_response(queries.gate_entry_view(row))


# --- P3.2: weighbridge tickets ----------------------------------------------


@router.post(
    "/tickets",
    response_model=schemas.TicketResponse,
    status_code=201,
)
def create_ticket(
    body: schemas.TicketCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_CREATE))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.TicketResponse:
    row = tickets.handle_create_ticket(
        session,
        context,
        gate_entry_id=body.gate_entry_id,
        station_id=body.station_id,
        replaces_ticket_id=body.replaces_ticket_id,
        idempotency_key=idempotency_key,
    )
    return _ticket_response(queries._ticket_view(row))


@router.get("/tickets", response_model=list[schemas.TicketResponse])
def list_tickets(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_READ))
    ],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    vehicle_registration_normalized: str | None = None,
    gate_entry_id: uuid.UUID | None = None,
    gate_entry_number: str | None = None,
    ticket_number: str | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    station_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    arrival_from: datetime | None = None,
    arrival_to: datetime | None = None,
    finalized_from: datetime | None = None,
    finalized_to: datetime | None = None,
    voided_from: datetime | None = None,
    voided_to: datetime | None = None,
    exclude_active_inspection: bool = False,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.TicketResponse]:
    views = queries.list_tickets(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        vehicle_registration_normalized=vehicle_registration_normalized,
        gate_entry_id=gate_entry_id,
        gate_entry_number=gate_entry_number,
        ticket_number=ticket_number,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        station_id=station_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        arrival_from=arrival_from,
        arrival_to=arrival_to,
        finalized_from=finalized_from,
        finalized_to=finalized_to,
        voided_from=voided_from,
        voided_to=voided_to,
        exclude_active_inspection=exclude_active_inspection,
        limit=limit,
        offset=offset,
    )
    return [_ticket_response(view) for view in views]


@router.get(
    "/tickets/{ticket_id}",
    response_model=schemas.TicketResponse,
)
def get_ticket(
    ticket_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_READ))
    ],
) -> schemas.TicketResponse:
    return _ticket_response(queries.get_ticket(session, ticket_id, context.org_id))


@router.get(
    "/tickets/{ticket_id}/replacement",
    response_model=schemas.TicketResponse,
)
def get_replacement_ticket(
    ticket_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_READ))
    ],
) -> schemas.TicketResponse:
    return _ticket_response(queries.get_replacement_ticket(session, ticket_id, context.org_id))


@router.get(
    "/tickets/{ticket_id}/detail",
    response_model=schemas.TicketDetailResponse,
)
def get_ticket_detail(
    ticket_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_READ))
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.TicketDetailResponse:
    detail = queries.get_ticket_detail(
        session,
        ticket_id,
        context.org_id,
        measurement_limit=limit,
        measurement_offset=offset,
    )
    return schemas.TicketDetailResponse(
        ticket=_ticket_response(detail.ticket),
        gate_entry=_gate_entry_response(detail.gate_entry),
        measurements=[_measurement_response(m) for m in detail.measurements],
    )


@router.post(
    "/tickets/{ticket_id}/measurements",
    response_model=schemas.MeasurementResponse,
    status_code=201,
)
def record_measurement(
    ticket_id: uuid.UUID,
    body: schemas.MeasurementRecordRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_WEIGH))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.MeasurementResponse:
    event = tickets.handle_record_measurement(
        session,
        context,
        ticket_id=ticket_id,
        measurement_role=body.measurement_role,
        weight_value=body.weight_value,
        unit_id=body.unit_id,
        measured_at=body.measured_at,
        idempotency_key=idempotency_key,
    )
    return _measurement_response(queries._event_view(event))


@router.get(
    "/tickets/{ticket_id}/measurements",
    response_model=list[schemas.MeasurementResponse],
)
def list_measurements(
    ticket_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_READ))
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.MeasurementResponse]:
    views = queries.list_measurements(
        session, ticket_id, context.org_id, limit=limit, offset=offset
    )
    return [_measurement_response(view) for view in views]


@router.post(
    "/tickets/{ticket_id}/reweigh",
    response_model=schemas.MeasurementResponse,
)
def reweigh_measurement(
    ticket_id: uuid.UUID,
    body: schemas.ReweighRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_REWEIGH))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.MeasurementResponse:
    event = tickets.handle_reweigh_measurement(
        session,
        context,
        ticket_id=ticket_id,
        measurement_role=body.measurement_role,
        weight_value=body.weight_value,
        unit_id=body.unit_id,
        measured_at=body.measured_at,
        reweigh_reason=body.reweigh_reason,
        idempotency_key=idempotency_key,
    )
    return _measurement_response(queries._event_view(event))


@router.post(
    "/tickets/{ticket_id}/finalize",
    response_model=schemas.TicketResponse,
)
def finalize_ticket(
    ticket_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_FINALIZE))
    ],
    idempotency_key: IdempotencyKey = None,
    expected_version: int | None = None,
) -> schemas.TicketResponse:
    row = tickets.handle_finalize_ticket(
        session,
        context,
        ticket_id=ticket_id,
        idempotency_key=idempotency_key,
        expected_version=expected_version,
    )
    return _ticket_response(queries._ticket_view(row))


@router.post(
    "/tickets/{ticket_id}/void",
    response_model=schemas.TicketResponse,
)
def void_ticket(
    ticket_id: uuid.UUID,
    body: schemas.VoidRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.WEIGHBRIDGE_TICKETS_VOID))
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.TicketResponse:
    row = tickets.handle_void_ticket(
        session,
        context,
        ticket_id=ticket_id,
        reason=body.reason,
        idempotency_key=idempotency_key,
    )
    return _ticket_response(queries._ticket_view(row))


# --- P3.3: quality parameters, specifications, policies, inspections -------------


def _decimal_str(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _qparam_response(
    view: quality_queries.QualityParameterView,
) -> schemas.QualityParameterResponse:
    return schemas.QualityParameterResponse(
        **{
            **view.__dict__,
            "min_value": format(view.min_value, "f"),
            "max_value": format(view.max_value, "f"),
        }
    )


def _qpolicy_response(view: quality_queries.DeductionPolicyView) -> schemas.DeductionPolicyResponse:
    return schemas.DeductionPolicyResponse(
        **{
            **view.__dict__,
            "reference_value": _decimal_str(view.reference_value),
            "fixed_mass_kg": _decimal_str(view.fixed_mass_kg),
            "tare_per_package_kg": _decimal_str(view.tare_per_package_kg),
        }
    )


def _qrequirement_response(
    view: quality_queries.QualitySpecificationRequirementView,
) -> schemas.QualityRequirementResponse:
    return schemas.QualityRequirementResponse(
        **{
            **view.__dict__,
            "parameter_min_value": format(view.parameter_min_value, "f"),
            "parameter_max_value": format(view.parameter_max_value, "f"),
            "reference_value": _decimal_str(view.reference_value),
            "min_acceptable": _decimal_str(view.min_acceptable),
            "max_acceptable": _decimal_str(view.max_acceptable),
            "warning_threshold": _decimal_str(view.warning_threshold),
            "rejection_threshold": _decimal_str(view.rejection_threshold),
        }
    )


def _qspec_response(
    view: quality_queries.QualitySpecificationView,
) -> schemas.QualitySpecificationResponse:
    return schemas.QualitySpecificationResponse(**view.__dict__)


def _qspec_detail_response(
    view: quality_queries.QualitySpecificationDetailView,
) -> schemas.QualitySpecificationDetailResponse:
    return schemas.QualitySpecificationDetailResponse(
        specification=_qspec_response(view.specification),
        requirements=[_qrequirement_response(item) for item in view.requirements],
    )


def _qinsp_response(
    view: quality_queries.QualityInspectionView,
) -> schemas.QualityInspectionResponse:
    return schemas.QualityInspectionResponse(**view.__dict__)


def _qsample_response(view: quality_queries.QualitySampleView) -> schemas.QualitySampleResponse:
    return schemas.QualitySampleResponse(**view.__dict__)


def _qobs_response(
    view: quality_queries.QualityObservationView,
) -> schemas.QualityObservationResponse:
    return schemas.QualityObservationResponse(
        **{
            **view.__dict__,
            "observed_value": format(view.observed_value, "f"),
        }
    )


def _qline_response(
    view: quality_queries.QualityEvaluationDeductionView,
) -> schemas.QualityEvaluationDeductionResponse:
    return schemas.QualityEvaluationDeductionResponse(
        **{
            **view.__dict__,
            "basis_quantity": format(view.basis_quantity, "f"),
            "deduction_amount": format(view.deduction_amount, "f"),
        }
    )


def _qeval_response(
    view: quality_queries.QualityEvaluationView,
) -> schemas.QualityEvaluationResponse:
    return schemas.QualityEvaluationResponse(
        **{
            **view.__dict__,
            "physical_net_load": format(view.physical_net_load, "f"),
            "total_deduction": format(view.total_deduction, "f"),
            "quality_adjusted_quantity": format(view.quality_adjusted_quantity, "f"),
            "warnings": list(view.warnings),
        }
    )


def _qeval_detail_response(
    view: quality_queries.QualityEvaluationDetailView,
) -> schemas.QualityEvaluationDetailResponse:
    return schemas.QualityEvaluationDetailResponse(
        evaluation=_qeval_response(view.evaluation),
        deduction_lines=[_qline_response(item) for item in view.deduction_lines],
    )


def _qdecision_response(
    view: quality_queries.QualityDecisionView,
) -> schemas.QualityDecisionResponse:
    return schemas.QualityDecisionResponse(**view.__dict__)


# --- Quality parameters -----------------------------------------------------


@router.post(
    "/quality-parameters",
    response_model=schemas.QualityParameterResponse,
    status_code=201,
)
def create_quality_parameter(
    body: schemas.QualityParameterCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.QualityParameterResponse:
    row = quality_specifications.handle_create_parameter(
        session,
        context,
        code=body.code,
        name=body.name,
        description=body.description,
        min_value=body.min_value,
        max_value=body.max_value,
        decimal_places=body.decimal_places,
        measurement_method=body.measurement_method,
    )
    return _qparam_response(quality_queries.parameter_view(row))


@router.get("/quality-parameters", response_model=list[schemas.QualityParameterResponse])
def list_quality_parameters(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
    is_active: bool | None = None,
    code: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityParameterResponse]:
    views = quality_queries.list_parameters(
        session,
        context.org_id,
        is_active=is_active,
        code=code,
        limit=limit,
        offset=offset,
    )
    return [_qparam_response(view) for view in views]


@router.get(
    "/quality-parameters/{parameter_id}",
    response_model=schemas.QualityParameterResponse,
)
def get_quality_parameter(
    parameter_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
) -> schemas.QualityParameterResponse:
    return _qparam_response(quality_queries.get_parameter(session, parameter_id, context.org_id))


@router.patch(
    "/quality-parameters/{parameter_id}",
    response_model=schemas.QualityParameterResponse,
)
def update_quality_parameter(
    parameter_id: uuid.UUID,
    body: schemas.QualityParameterUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.QualityParameterResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = quality_specifications.handle_update_parameter(
        session, context, parameter_id=parameter_id, changes=changes
    )
    return _qparam_response(quality_queries.parameter_view(row))


# --- Quality deduction policies ---------------------------------------------


@router.post(
    "/quality-deduction-policies",
    response_model=schemas.DeductionPolicyResponse,
    status_code=201,
)
def create_deduction_policy(
    body: schemas.DeductionPolicyCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.DeductionPolicyResponse:
    row = quality_specifications.handle_create_policy(
        session,
        context,
        code=body.code,
        policy_type=body.policy_type,
        calculation_basis=body.calculation_basis,
        effective_from=body.effective_from,
        effective_to=body.effective_to,
        branch_id=body.branch_id,
        parameter_id=body.parameter_id,
        reference_value=body.reference_value,
        fixed_mass_kg=body.fixed_mass_kg,
        tare_per_package_kg=body.tare_per_package_kg,
        rounding_scale=body.rounding_scale,
        affects=body.affects,
        description=body.description,
    )
    return _qpolicy_response(quality_queries.policy_view(row))


@router.get(
    "/quality-deduction-policies",
    response_model=list[schemas.DeductionPolicyResponse],
)
def list_deduction_policies(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
    status: str | None = None,
    statuses: Statuses = None,
    policy_type: str | None = None,
    parameter_id: uuid.UUID | None = None,
    code: str | None = None,
    branch_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.DeductionPolicyResponse]:
    views = quality_queries.list_policies(
        session,
        context.org_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        policy_type=policy_type,
        parameter_id=parameter_id,
        code=code,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )
    return [_qpolicy_response(view) for view in views]


@router.get(
    "/quality-deduction-policies/{policy_id}",
    response_model=schemas.DeductionPolicyResponse,
)
def get_deduction_policy(
    policy_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
) -> schemas.DeductionPolicyResponse:
    return _qpolicy_response(quality_queries.get_policy(session, policy_id, context.org_id))


@router.patch(
    "/quality-deduction-policies/{policy_id}",
    response_model=schemas.DeductionPolicyResponse,
)
def update_deduction_policy(
    policy_id: uuid.UUID,
    body: schemas.DeductionPolicyUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
    expected_version: int | None = None,
) -> schemas.DeductionPolicyResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = quality_specifications.handle_update_policy(
        session,
        context,
        policy_id=policy_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _qpolicy_response(quality_queries.policy_view(row))


@router.post(
    "/quality-deduction-policies/{policy_id}/new-version",
    response_model=schemas.DeductionPolicyResponse,
    status_code=201,
)
def new_deduction_policy_version(
    policy_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.DeductionPolicyResponse:
    row = quality_specifications.handle_new_policy_version(session, context, policy_id=policy_id)
    return _qpolicy_response(quality_queries.policy_view(row))


@router.post(
    "/quality-deduction-policies/{policy_id}/approve",
    response_model=schemas.DeductionPolicyResponse,
)
def approve_deduction_policy(
    policy_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.DeductionPolicyResponse:
    row = quality_specifications.handle_transition_policy(
        session,
        context,
        policy_id=policy_id,
        target="approved",
        expected_version=expected_version,
    )
    return _qpolicy_response(quality_queries.policy_view(row))


@router.post(
    "/quality-deduction-policies/{policy_id}/activate",
    response_model=schemas.DeductionPolicyResponse,
)
def activate_deduction_policy(
    policy_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.DeductionPolicyResponse:
    row = quality_specifications.handle_transition_policy(
        session,
        context,
        policy_id=policy_id,
        target="active",
        expected_version=expected_version,
    )
    return _qpolicy_response(quality_queries.policy_view(row))


@router.post(
    "/quality-deduction-policies/{policy_id}/retire",
    response_model=schemas.DeductionPolicyResponse,
)
def retire_deduction_policy(
    policy_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.DeductionPolicyResponse:
    row = quality_specifications.handle_transition_policy(
        session,
        context,
        policy_id=policy_id,
        target="retired",
        reason=body.reason,
        expected_version=expected_version,
    )
    return _qpolicy_response(quality_queries.policy_view(row))


# --- Quality specifications -------------------------------------------------


@router.post(
    "/quality-specifications",
    response_model=schemas.QualitySpecificationDetailResponse,
    status_code=201,
)
def create_quality_specification(
    body: schemas.QualitySpecificationCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.QualitySpecificationDetailResponse:
    row = quality_specifications.handle_create_specification(
        session,
        context,
        code=body.code,
        effective_from=body.effective_from,
        effective_to=body.effective_to,
        branch_id=body.branch_id,
        description=body.description,
        contract_id=body.contract_id,
        product_id=body.product_id,
        packaging_policy_id=body.packaging_policy_id,
        requirements=[item.model_dump() for item in body.requirements],
    )
    return _qspec_detail_response(
        quality_queries.specification_detail_view(session, row, context.org_id)
    )


@router.get(
    "/quality-specifications",
    response_model=list[schemas.QualitySpecificationResponse],
)
def list_quality_specifications(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
    status: str | None = None,
    statuses: Statuses = None,
    code: str | None = None,
    contract_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualitySpecificationResponse]:
    views = quality_queries.list_specifications(
        session,
        context.org_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        code=code,
        contract_id=contract_id,
        product_id=product_id,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )
    return [_qspec_response(view) for view in views]


@router.get(
    "/quality-specifications/{specification_id}",
    response_model=schemas.QualitySpecificationDetailResponse,
)
def get_quality_specification(
    specification_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_READ)),
    ],
) -> schemas.QualitySpecificationDetailResponse:
    return _qspec_detail_response(
        quality_queries.get_specification_detail(session, specification_id, context.org_id)
    )


@router.patch(
    "/quality-specifications/{specification_id}",
    response_model=schemas.QualitySpecificationDetailResponse,
)
def update_quality_specification(
    specification_id: uuid.UUID,
    body: schemas.QualitySpecificationUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualitySpecificationDetailResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = quality_specifications.handle_update_specification(
        session,
        context,
        specification_id=specification_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _qspec_detail_response(
        quality_queries.specification_detail_view(session, row, context.org_id)
    )


@router.post(
    "/quality-specifications/{specification_id}/requirements",
    response_model=schemas.QualityRequirementResponse,
    status_code=201,
)
def add_quality_requirement(
    specification_id: uuid.UUID,
    body: schemas.QualityRequirementCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualityRequirementResponse:
    row = quality_specifications.handle_add_requirement(
        session,
        context,
        specification_id=specification_id,
        data=body.model_dump(),
        expected_version=expected_version,
    )
    detail = quality_queries.get_specification_detail(session, specification_id, context.org_id)
    view = next(item for item in detail.requirements if item.id == row.id)
    return _qrequirement_response(view)


@router.patch(
    "/quality-specifications/{specification_id}/requirements/{requirement_id}",
    response_model=schemas.QualityRequirementResponse,
)
def update_quality_requirement(
    specification_id: uuid.UUID,
    requirement_id: uuid.UUID,
    body: schemas.QualityRequirementUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualityRequirementResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = quality_specifications.handle_update_requirement(
        session,
        context,
        specification_id=specification_id,
        requirement_id=requirement_id,
        changes=changes,
        expected_version=expected_version,
    )
    detail = quality_queries.get_specification_detail(session, specification_id, context.org_id)
    view = next(item for item in detail.requirements if item.id == row.id)
    return _qrequirement_response(view)


@router.delete(
    "/quality-specifications/{specification_id}/requirements/{requirement_id}",
    status_code=204,
)
def delete_quality_requirement(
    specification_id: uuid.UUID,
    requirement_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
    expected_version: int | None = None,
) -> None:
    quality_specifications.handle_delete_requirement(
        session,
        context,
        specification_id=specification_id,
        requirement_id=requirement_id,
        expected_version=expected_version,
    )


@router.post(
    "/quality-specifications/{specification_id}/new-version",
    response_model=schemas.QualitySpecificationDetailResponse,
    status_code=201,
)
def new_quality_specification_version(
    specification_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_MANAGE)),
    ],
) -> schemas.QualitySpecificationDetailResponse:
    row = quality_specifications.handle_new_specification_version(
        session, context, specification_id=specification_id
    )
    return _qspec_detail_response(
        quality_queries.specification_detail_view(session, row, context.org_id)
    )


@router.post(
    "/quality-specifications/{specification_id}/approve",
    response_model=schemas.QualitySpecificationResponse,
)
def approve_quality_specification(
    specification_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualitySpecificationResponse:
    row = quality_specifications.handle_transition_specification(
        session,
        context,
        specification_id=specification_id,
        target="approved",
        expected_version=expected_version,
    )
    return _qspec_response(quality_queries.get_specification(session, row.id, context.org_id))


@router.post(
    "/quality-specifications/{specification_id}/activate",
    response_model=schemas.QualitySpecificationResponse,
)
def activate_quality_specification(
    specification_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualitySpecificationResponse:
    row = quality_specifications.handle_transition_specification(
        session,
        context,
        specification_id=specification_id,
        target="active",
        expected_version=expected_version,
    )
    return _qspec_response(quality_queries.get_specification(session, row.id, context.org_id))


@router.post(
    "/quality-specifications/{specification_id}/retire",
    response_model=schemas.QualitySpecificationResponse,
)
def retire_quality_specification(
    specification_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_SPECIFICATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
) -> schemas.QualitySpecificationResponse:
    row = quality_specifications.handle_transition_specification(
        session,
        context,
        specification_id=specification_id,
        target="retired",
        reason=body.reason,
        expected_version=expected_version,
    )
    return _qspec_response(quality_queries.get_specification(session, row.id, context.org_id))


# --- Quality inspections, samples, observations, evaluations, decisions -------


@router.post(
    "/quality-inspections",
    response_model=schemas.QualityInspectionResponse,
    status_code=201,
)
def create_quality_inspection(
    body: schemas.QualityInspectionCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_CREATE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityInspectionResponse:
    row = quality_inspections.handle_create_inspection(
        session,
        context,
        weighbridge_ticket_id=body.weighbridge_ticket_id,
        specification_id=body.specification_id,
        inspection_date=body.inspection_date,
        inspected_at=body.inspected_at,
        inspection_method=body.inspection_method,
        supplier_party_id=body.supplier_party_id,
        product_id=body.product_id,
        product_variant_id=body.product_variant_id,
        idempotency_key=idempotency_key,
    )
    return _qinsp_response(quality_queries.inspection_view(row))


@router.get(
    "/quality-inspections",
    response_model=list[schemas.QualityInspectionResponse],
)
def list_quality_inspections(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    gate_entry_id: uuid.UUID | None = None,
    weighbridge_ticket_id: uuid.UUID | None = None,
    inspection_number: str | None = None,
    specification_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    decision_outcome: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityInspectionResponse]:
    views = quality_queries.list_inspections(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        gate_entry_id=gate_entry_id,
        weighbridge_ticket_id=weighbridge_ticket_id,
        inspection_number=inspection_number,
        specification_id=specification_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        decision_outcome=decision_outcome,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_qinsp_response(view) for view in views]


@router.get(
    "/quality-inspections/{inspection_id}",
    response_model=schemas.QualityInspectionResponse,
)
def get_quality_inspection(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
) -> schemas.QualityInspectionResponse:
    return _qinsp_response(quality_queries.get_inspection(session, inspection_id, context.org_id))


@router.get(
    "/quality-inspections/{inspection_id}/detail",
    response_model=schemas.QualityInspectionDetailResponse,
)
def get_quality_inspection_detail(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
    sample_limit: Limit = 50,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.QualityInspectionDetailResponse:
    detail = quality_queries.get_inspection_detail(
        session,
        inspection_id,
        context.org_id,
        sample_limit=sample_limit,
        observation_limit=limit,
        observation_offset=offset,
    )
    return schemas.QualityInspectionDetailResponse(
        inspection=_qinsp_response(detail.inspection),
        samples=[_qsample_response(item) for item in detail.samples],
        observations=[_qobs_response(item) for item in detail.observations],
        current_evaluation=None
        if detail.current_evaluation is None
        else _qeval_response(detail.current_evaluation),
        decision=None if detail.decision is None else _qdecision_response(detail.decision),
    )


@router.post(
    "/quality-inspections/{inspection_id}/samples",
    response_model=schemas.QualitySampleResponse,
    status_code=201,
)
def record_quality_sample(
    inspection_id: uuid.UUID,
    body: schemas.QualitySampleCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_RECORD)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualitySampleResponse:
    row = quality_inspections.handle_record_sample(
        session,
        context,
        inspection_id=inspection_id,
        collected_at=body.collected_at,
        notes=body.notes,
        idempotency_key=idempotency_key,
    )
    return _qsample_response(quality_queries.sample_view(row))


@router.get(
    "/quality-inspections/{inspection_id}/samples",
    response_model=list[schemas.QualitySampleResponse],
)
def list_quality_samples(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualitySampleResponse]:
    views = quality_queries.list_samples(
        session, inspection_id, context.org_id, limit=limit, offset=offset
    )
    return [_qsample_response(view) for view in views]


@router.post(
    "/quality-inspections/{inspection_id}/designated-sample",
    response_model=schemas.QualityInspectionResponse,
)
def designate_quality_sample(
    inspection_id: uuid.UUID,
    body: schemas.DesignateSampleRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_RECORD)),
    ],
    expected_version: int | None = None,
) -> schemas.QualityInspectionResponse:
    row = quality_inspections.handle_designate_sample(
        session,
        context,
        inspection_id=inspection_id,
        sample_id=body.sample_id,
        reason=body.reason,
        expected_version=expected_version,
    )
    return _qinsp_response(quality_queries.inspection_view(row))


@router.post(
    "/quality-inspections/{inspection_id}/observations",
    response_model=schemas.QualityObservationResponse,
    status_code=201,
)
def record_quality_observation(
    inspection_id: uuid.UUID,
    body: schemas.QualityObservationCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_RECORD)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityObservationResponse:
    row = quality_inspections.handle_record_observation(
        session,
        context,
        inspection_id=inspection_id,
        sample_id=body.sample_id,
        parameter_id=body.parameter_id,
        value=body.value,
        measured_at=body.measured_at,
        measurement_method=body.measurement_method,
        idempotency_key=idempotency_key,
    )
    return _qobs_response(
        quality_queries.get_observation(session, inspection_id, row.id, context.org_id)
    )


@router.get(
    "/quality-inspections/{inspection_id}/observations",
    response_model=list[schemas.QualityObservationResponse],
)
def list_quality_observations(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
    parameter_id: uuid.UUID | None = None,
    sample_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityObservationResponse]:
    views = quality_queries.list_observations(
        session,
        inspection_id,
        context.org_id,
        parameter_id=parameter_id,
        sample_id=sample_id,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [_qobs_response(view) for view in views]


@router.post(
    "/quality-inspections/{inspection_id}/observations/{observation_id}/correct",
    response_model=schemas.QualityObservationResponse,
    status_code=201,
)
def correct_quality_observation(
    inspection_id: uuid.UUID,
    observation_id: uuid.UUID,
    body: schemas.QualityObservationCorrectRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_RECORD)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityObservationResponse:
    row = quality_inspections.handle_correct_observation(
        session,
        context,
        inspection_id=inspection_id,
        observation_id=observation_id,
        value=body.value,
        reason=body.reason,
        measured_at=body.measured_at,
        measurement_method=body.measurement_method,
        idempotency_key=idempotency_key,
    )
    return _qobs_response(
        quality_queries.get_observation(session, inspection_id, row.id, context.org_id)
    )


@router.post(
    "/quality-inspections/{inspection_id}/evaluate",
    response_model=schemas.QualityEvaluationDetailResponse,
    status_code=201,
)
def evaluate_quality_inspection(
    inspection_id: uuid.UUID,
    body: schemas.QualityEvaluateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_EVALUATE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityEvaluationDetailResponse:
    row = quality_inspections.handle_evaluate(
        session,
        context,
        inspection_id=inspection_id,
        packaging_quantity=body.packaging_quantity,
        expected_version=body.expected_version,
        idempotency_key=idempotency_key,
    )
    return _qeval_detail_response(
        quality_queries.get_evaluation(session, inspection_id, row.id, context.org_id)
    )


@router.get(
    "/quality-inspections/{inspection_id}/evaluation",
    response_model=schemas.QualityEvaluationDetailResponse,
)
def get_current_quality_evaluation(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
) -> schemas.QualityEvaluationDetailResponse:
    return _qeval_detail_response(
        quality_queries.get_current_evaluation(session, inspection_id, context.org_id)
    )


@router.get(
    "/quality-inspections/{inspection_id}/evaluations",
    response_model=list[schemas.QualityEvaluationResponse],
)
def list_quality_evaluations(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityEvaluationResponse]:
    views = quality_queries.list_evaluations(
        session, inspection_id, context.org_id, limit=limit, offset=offset
    )
    return [_qeval_response(view) for view in views]


@router.get(
    "/quality-inspections/{inspection_id}/evaluations/{evaluation_id}",
    response_model=schemas.QualityEvaluationDetailResponse,
)
def get_quality_evaluation(
    inspection_id: uuid.UUID,
    evaluation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
) -> schemas.QualityEvaluationDetailResponse:
    return _qeval_detail_response(
        quality_queries.get_evaluation(session, inspection_id, evaluation_id, context.org_id)
    )


@router.post(
    "/quality-inspections/{inspection_id}/submit-review",
    response_model=schemas.QualityInspectionResponse,
)
def submit_quality_inspection_review(
    inspection_id: uuid.UUID,
    body: schemas.QualitySubmitReviewRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_EVALUATE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityInspectionResponse:
    row = quality_inspections.handle_submit_review(
        session,
        context,
        inspection_id=inspection_id,
        expected_version=body.expected_version,
        idempotency_key=idempotency_key,
    )
    return _qinsp_response(quality_queries.inspection_view(row))


@router.post(
    "/quality-inspections/{inspection_id}/finalize",
    response_model=schemas.QualityDecisionResponse,
    status_code=201,
)
def finalize_quality_decision(
    inspection_id: uuid.UUID,
    body: schemas.QualityFinalizeDecisionRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_FINALIZE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityDecisionResponse:
    row = quality_inspections.handle_finalize_decision(
        session,
        context,
        inspection_id=inspection_id,
        outcome=body.outcome,
        reason=body.reason,
        override_reason=body.override_reason,
        expected_version=body.expected_version,
        idempotency_key=idempotency_key,
    )
    return _qdecision_response(quality_queries.decision_view(row))


@router.get(
    "/quality-inspections/{inspection_id}/decision",
    response_model=schemas.QualityDecisionResponse,
)
def get_quality_decision(
    inspection_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_READ)),
    ],
) -> schemas.QualityDecisionResponse:
    return _qdecision_response(quality_queries.get_decision(session, inspection_id, context.org_id))


@router.post(
    "/quality-inspections/{inspection_id}/reinspect",
    response_model=schemas.QualityInspectionResponse,
    status_code=201,
)
def request_quality_reinspection(
    inspection_id: uuid.UUID,
    body: schemas.QualityReinspectRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_REINSPECT)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityInspectionResponse:
    row = quality_inspections.handle_reinspect(
        session,
        context,
        inspection_id=inspection_id,
        reason=body.reason,
        specification_id=body.specification_id,
        idempotency_key=idempotency_key,
    )
    return _qinsp_response(quality_queries.inspection_view(row))


@router.post(
    "/quality-inspections/{inspection_id}/void",
    response_model=schemas.QualityInspectionResponse,
)
def void_quality_inspection(
    inspection_id: uuid.UUID,
    body: schemas.QualityVoidInspectionRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_INSPECTIONS_VOID)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.QualityInspectionResponse:
    row = quality_inspections.handle_void_inspection(
        session,
        context,
        inspection_id=inspection_id,
        reason=body.reason,
        idempotency_key=idempotency_key,
    )
    return _qinsp_response(quality_queries.inspection_view(row))


# --- Bounded quality operational queries ------------------------------------


@router.get(
    "/quality-operations/inspections",
    response_model=list[schemas.QualityInspectionResponse],
)
def list_quality_operational_inspections(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_OPERATIONS_READ)),
    ],
    view: str,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityInspectionResponse]:
    views = quality_queries.list_operational_inspections(
        session,
        context.org_id,
        view=view,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_qinsp_response(item) for item in views]


@router.get(
    "/quality-operations/decisions",
    response_model=list[schemas.QualityDecisionResponse],
)
def list_quality_operational_decisions(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.QUALITY_OPERATIONS_READ)),
    ],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    outcome: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.QualityDecisionResponse]:
    views = quality_queries.list_operational_decisions(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        outcome=outcome,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_qdecision_response(item) for item in views]


# --- P3.4: purchase receipts ------------------------------------------------


@router.post(
    "/purchase-receipts",
    response_model=schemas.PurchaseReceiptResponse,
    status_code=201,
)
def create_purchase_receipt(
    body: schemas.PurchaseReceiptCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_CREATE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.PurchaseReceiptResponse:
    row = receipts.handle_create_receipt(
        session,
        context,
        quality_inspection_id=body.quality_inspection_id,
        warehouse_id=body.warehouse_id,
        location_id=body.location_id,
        receipt_date=body.receipt_date,
        notes=body.notes,
        idempotency_key=idempotency_key,
    )
    return _receipt_response(receipt_queries.receipt_view(row))


@router.get(
    "/purchase-receipts",
    response_model=list[schemas.PurchaseReceiptResponse],
)
def list_purchase_receipts(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_READ)),
    ],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    purchase_order_line_id: uuid.UUID | None = None,
    gate_entry_id: uuid.UUID | None = None,
    weighbridge_ticket_id: uuid.UUID | None = None,
    quality_inspection_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    lot_id: uuid.UUID | None = None,
    inventory_transaction_id: uuid.UUID | None = None,
    inventory_movement_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    receipt_number: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.PurchaseReceiptResponse]:
    views = receipt_queries.list_receipts(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        purchase_order_line_id=purchase_order_line_id,
        gate_entry_id=gate_entry_id,
        weighbridge_ticket_id=weighbridge_ticket_id,
        quality_inspection_id=quality_inspection_id,
        product_id=product_id,
        warehouse_id=warehouse_id,
        location_id=location_id,
        lot_id=lot_id,
        inventory_transaction_id=inventory_transaction_id,
        inventory_movement_id=inventory_movement_id,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        receipt_number=receipt_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_receipt_response(view) for view in views]


@router.get(
    "/purchase-receipts/{receipt_id}",
    response_model=schemas.PurchaseReceiptResponse,
)
def get_purchase_receipt(
    receipt_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_READ)),
    ],
) -> schemas.PurchaseReceiptResponse:
    return _receipt_response(receipt_queries.get_receipt(session, receipt_id, context.org_id))


@router.patch(
    "/purchase-receipts/{receipt_id}",
    response_model=schemas.PurchaseReceiptResponse,
)
def update_purchase_receipt(
    receipt_id: uuid.UUID,
    body: schemas.PurchaseReceiptUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_UPDATE)),
    ],
    expected_version: int | None = None,
) -> schemas.PurchaseReceiptResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    row = receipts.handle_update_receipt(
        session,
        context,
        receipt_id=receipt_id,
        changes=changes,
        expected_version=expected_version,
    )
    return _receipt_response(receipt_queries.receipt_view(row))


@router.post(
    "/purchase-receipts/{receipt_id}/post",
    response_model=schemas.PurchaseReceiptResponse,
)
def post_purchase_receipt(
    receipt_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_POST)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.PurchaseReceiptResponse:
    row = receipts.handle_post_receipt(
        session,
        context,
        receipt_id=receipt_id,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _receipt_response(receipt_queries.receipt_view(row))


@router.post(
    "/purchase-receipts/{receipt_id}/cancel",
    response_model=schemas.PurchaseReceiptResponse,
)
def cancel_purchase_receipt(
    receipt_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_CANCEL)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.PurchaseReceiptResponse:
    row = receipts.handle_cancel_receipt(
        session,
        context,
        receipt_id=receipt_id,
        reason=body.reason,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _receipt_response(receipt_queries.receipt_view(row))


@router.post(
    "/purchase-receipts/{receipt_id}/reverse",
    response_model=schemas.PurchaseReceiptResponse,
)
def reverse_purchase_receipt(
    receipt_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.PURCHASE_RECEIPTS_REVERSE)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.PurchaseReceiptResponse:
    row = receipts.handle_reverse_receipt(
        session,
        context,
        receipt_id=receipt_id,
        reason=body.reason,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _receipt_response(receipt_queries.receipt_view(row))


# --- P3.5: procurement reconciliations --------------------------------------


@router.post(
    "/reconciliations",
    response_model=schemas.ReconciliationResponse,
    status_code=201,
)
def create_reconciliation(
    body: schemas.ReconciliationCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_CREATE)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationResponse:
    row = reconciliations.handle_create_reconciliation(
        session,
        context,
        scope_type=body.scope_type,
        purchase_order_id=body.purchase_order_id,
        contract_id=body.contract_id,
        reconciliation_date=body.reconciliation_date,
        notes=body.notes,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_response(reconciliation_queries.reconciliation_view(row))


@router.get(
    "/reconciliations",
    response_model=list[schemas.ReconciliationResponse],
)
def list_reconciliations(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_READ)),
    ],
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    scope_type: str | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    reconciliation_number: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ReconciliationResponse]:
    views = reconciliation_queries.list_reconciliations(
        session,
        context.org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        scope_type=scope_type,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        reconciliation_number=reconciliation_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_reconciliation_response(view) for view in views]


@router.get(
    "/reconciliations/{reconciliation_id}",
    response_model=schemas.ReconciliationResponse,
)
def get_reconciliation(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_READ)),
    ],
) -> schemas.ReconciliationResponse:
    return _reconciliation_response(
        reconciliation_queries.get_reconciliation(session, reconciliation_id, context.org_id)
    )


@router.get(
    "/reconciliations/{reconciliation_id}/breakdown",
    response_model=schemas.ReconciliationBreakdownResponse,
)
def get_reconciliation_breakdown(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(
            require_any_permission(
                perms.RECONCILIATIONS_READ,
                perms.SETTLEMENT_PREPARATIONS_READ,
            )
        ),
    ],
    calculation_id: uuid.UUID | None = None,
) -> schemas.ReconciliationBreakdownResponse:
    view = reconciliation_queries.get_reconciliation_breakdown(
        session,
        reconciliation_id,
        context.org_id,
        calculation_id=calculation_id,
        require_approved=not context.has(perms.RECONCILIATIONS_READ),
    )
    return _reconciliation_breakdown_response(view)


@router.get(
    "/reconciliations/{reconciliation_id}/calculations",
    response_model=list[schemas.ReconciliationCalculationResponse],
)
def list_reconciliation_calculations(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_READ)),
    ],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ReconciliationCalculationResponse]:
    views = reconciliation_queries.list_reconciliation_calculations(
        session,
        reconciliation_id,
        context.org_id,
        limit=limit,
        offset=offset,
    )
    return [_reconciliation_calculation_response(view) for view in views]


@router.get(
    "/reconciliations/{reconciliation_id}/discrepancies",
    response_model=list[schemas.ReconciliationDiscrepancyResponse],
)
def list_reconciliation_discrepancies(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_READ)),
    ],
    calculation_id: uuid.UUID | None = None,
    status: str | None = None,
    severity: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ReconciliationDiscrepancyResponse]:
    views = reconciliation_queries.list_reconciliation_discrepancies(
        session,
        reconciliation_id,
        context.org_id,
        calculation_id=calculation_id,
        status=status,
        severity=severity,
        limit=limit,
        offset=offset,
    )
    return [_reconciliation_discrepancy_response(view) for view in views]


@router.post(
    "/reconciliations/{reconciliation_id}/discrepancies/{discrepancy_id}/resolve",
    response_model=schemas.ReconciliationDiscrepancyResponse,
)
def resolve_reconciliation_discrepancy(
    reconciliation_id: uuid.UUID,
    discrepancy_id: uuid.UUID,
    body: schemas.ReconciliationDiscrepancyResolveRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_RESOLVE_DISCREPANCY)),
    ],
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationDiscrepancyResponse:
    row = reconciliations.handle_resolve_discrepancy(
        session,
        context,
        reconciliation_id=reconciliation_id,
        discrepancy_id=discrepancy_id,
        reason=body.reason,
        evidence_reference=body.evidence_reference,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_discrepancy_response(reconciliation_queries.discrepancy_view(row))


@router.post(
    "/reconciliations/{reconciliation_id}/calculate",
    response_model=schemas.ReconciliationResponse,
)
def calculate_reconciliation(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_CALCULATE)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationResponse:
    row = reconciliations.handle_calculate_reconciliation(
        session,
        context,
        reconciliation_id=reconciliation_id,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_response(reconciliation_queries.reconciliation_view(row))


@router.post(
    "/reconciliations/{reconciliation_id}/approve",
    response_model=schemas.ReconciliationResponse,
)
def approve_reconciliation(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_APPROVE)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationResponse:
    row = reconciliations.handle_approve_reconciliation(
        session,
        context,
        reconciliation_id=reconciliation_id,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_response(reconciliation_queries.reconciliation_view(row))


@router.post(
    "/reconciliations/{reconciliation_id}/cancel",
    response_model=schemas.ReconciliationResponse,
)
def cancel_reconciliation(
    reconciliation_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_CANCEL)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationResponse:
    row = reconciliations.handle_cancel_reconciliation(
        session,
        context,
        reconciliation_id=reconciliation_id,
        reason=body.reason,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_response(reconciliation_queries.reconciliation_view(row))


@router.post(
    "/reconciliations/{reconciliation_id}/supersede",
    response_model=schemas.ReconciliationResponse,
    status_code=201,
)
def supersede_reconciliation(
    reconciliation_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.RECONCILIATIONS_SUPERSEDE)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.ReconciliationResponse:
    row = reconciliations.handle_supersede_reconciliation(
        session,
        context,
        reconciliation_id=reconciliation_id,
        reason=body.reason,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _reconciliation_response(reconciliation_queries.reconciliation_view(row))


# --- P3.5: settlement preparation -------------------------------------------


@router.post(
    "/reconciliations/{reconciliation_id}/settlement-preparations",
    response_model=schemas.SettlementPreparationResponse,
    status_code=201,
)
def prepare_settlement(
    reconciliation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.SETTLEMENT_PREPARATIONS_PREPARE)),
    ],
    body: schemas.SettlementPreparationCreateRequest | None = None,
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.SettlementPreparationResponse:
    row = reconciliations.handle_prepare_settlement(
        session,
        context,
        reconciliation_id=reconciliation_id,
        notes=None if body is None else body.notes,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _settlement_preparation_response(reconciliation_queries.settlement_view(row))


@router.get(
    "/settlement-preparations",
    response_model=list[schemas.SettlementPreparationResponse],
)
def list_settlement_preparations(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.SETTLEMENT_PREPARATIONS_READ)),
    ],
    branch_id: uuid.UUID | None = None,
    reconciliation_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    currency: str | None = None,
    status: str | None = None,
    statuses: Statuses = None,
    preparation_number: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.SettlementPreparationResponse]:
    views = reconciliation_queries.list_settlement_preparations(
        session,
        context.org_id,
        branch_id=branch_id,
        reconciliation_id=reconciliation_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        currency=currency,
        status=status,
        statuses=tuple(statuses) if statuses is not None else None,
        preparation_number=preparation_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [_settlement_preparation_response(view) for view in views]


@router.get(
    "/settlement-preparations/{preparation_id}",
    response_model=schemas.SettlementPreparationResponse,
)
def get_settlement_preparation(
    preparation_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.SETTLEMENT_PREPARATIONS_READ)),
    ],
) -> schemas.SettlementPreparationResponse:
    return _settlement_preparation_response(
        reconciliation_queries.get_settlement_preparation(session, preparation_id, context.org_id)
    )


@router.post(
    "/settlement-preparations/{preparation_id}/cancel",
    response_model=schemas.SettlementPreparationResponse,
)
def cancel_settlement_preparation(
    preparation_id: uuid.UUID,
    body: schemas.RequiredReasonRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.SETTLEMENT_PREPARATIONS_CANCEL)),
    ],
    expected_version: int | None = None,
    idempotency_key: IdempotencyKey = None,
) -> schemas.SettlementPreparationResponse:
    row = reconciliations.handle_cancel_settlement(
        session,
        context,
        preparation_id=preparation_id,
        reason=body.reason,
        expected_version=expected_version,
        idempotency_key=idempotency_key,
    )
    return _settlement_preparation_response(reconciliation_queries.settlement_view(row))


@router.get(
    "/suppliers/{supplier_party_id}/reconciliation-summary",
    response_model=schemas.SupplierReconciliationSummaryResponse,
)
def get_supplier_reconciliation_summary(
    supplier_party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(
            require_any_permission(
                perms.RECONCILIATIONS_READ,
                perms.SETTLEMENT_PREPARATIONS_READ,
            )
        ),
    ],
    branch_id: uuid.UUID | None = None,
) -> schemas.SupplierReconciliationSummaryResponse:
    view = reconciliation_queries.get_supplier_reconciliation_summary(
        session,
        supplier_party_id,
        context.org_id,
        branch_id=branch_id,
    )
    return _supplier_summary_response(view)


@router.get(
    "/contracts/{contract_id}/reconciliation-summary",
    response_model=schemas.ContractReconciliationSummaryResponse,
)
def get_contract_reconciliation_summary(
    contract_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(
            require_any_permission(
                perms.RECONCILIATIONS_READ,
                perms.SETTLEMENT_PREPARATIONS_READ,
            )
        ),
    ],
) -> schemas.ContractReconciliationSummaryResponse:
    view = reconciliation_queries.get_contract_reconciliation_summary(
        session, contract_id, context.org_id
    )
    return _contract_reconciliation_summary_response(view)
