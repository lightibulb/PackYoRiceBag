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
from pyrb.modules.iam.api import require_permission
from pyrb.modules.procurement.api import schemas
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application import queries
from pyrb.modules.procurement.application.commands import (
    contracts,
    gate_entries,
    purchase_orders,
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
