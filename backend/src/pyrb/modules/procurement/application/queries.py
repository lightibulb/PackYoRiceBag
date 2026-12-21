"""Procurement read services and view builders.

Application owns infrastructure imports so routes stay thin (P0.2 D6). Reads are
organization-bounded; a foreign document is indistinguishable from a missing one.
Alpha: no writes/commits and no audit events for reads (P1.4 read policy).
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.application.allocation import (
    allocated_by_contract_line,
    remaining_for_contract_line,
)
from pyrb.modules.procurement.application.dto import (
    ContractDetailView,
    ContractLineView,
    ContractView,
    PurchaseOrderDetailView,
    PurchaseOrderLineView,
    PurchaseOrderView,
)
from pyrb.modules.procurement.domain.errors import (
    ContractNotFoundError,
    ProcurementInvalidError,
    PurchaseOrderNotFoundError,
)
from pyrb.modules.procurement.domain.rules import CONTRACT_STATUSES, PO_STATUSES
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
    PurchaseOrderLineRepository,
    PurchaseOrderRepository,
)


def contract_view(row: Contract) -> ContractView:
    return ContractView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        contract_number=row.contract_number,
        supplier_party_id=row.supplier_party_id,
        contract_date=row.contract_date,
        effective_date=row.effective_date,
        expiry_date=row.expiry_date,
        currency=row.currency,
        status=row.status,
        external_ref=row.external_ref,
        notes=row.notes,
        delivery_terms=row.delivery_terms,
        payment_terms=row.payment_terms,
        commercial_terms=row.commercial_terms,
        revision=row.revision,
        version=row.version,
        total_amount=Decimal(row.total_amount),
        submitted_at=row.submitted_at,
        submitted_by_id=row.submitted_by_id,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        closed_at=row.closed_at,
        closed_by_id=row.closed_by_id,
        close_reason=row.close_reason,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def contract_line_view(
    row: ContractLine,
    *,
    allocated_quantity: Decimal,
) -> ContractLineView:
    remaining = remaining_for_contract_line(row, allocated_quantity)
    return ContractLineView(
        id=row.id,
        contract_id=row.contract_id,
        line_number=row.line_number,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contracted_quantity=Decimal(row.contracted_quantity),
        unit_id=row.unit_id,
        unit_code_snapshot=row.unit_code_snapshot,
        unit_factor_snapshot=Decimal(row.unit_factor_snapshot),
        price_basis_quantity=Decimal(row.price_basis_quantity),
        price_basis_unit_id=row.price_basis_unit_id,
        price_basis_unit_code_snapshot=row.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(row.price_basis_unit_factor_snapshot),
        dimension_code=row.dimension_code,
        unit_price=Decimal(row.unit_price),
        quantity_tolerance_percent=None
        if row.quantity_tolerance_percent is None
        else Decimal(row.quantity_tolerance_percent),
        delivery_window_start_date=row.delivery_window_start_date,
        delivery_window_end_date=row.delivery_window_end_date,
        commercial_notes=row.commercial_notes,
        line_amount=Decimal(row.line_amount),
        calculation_trace=dict(row.calculation_trace),
        allocated_quantity=allocated_quantity,
        remaining_quantity=remaining,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def contract_detail_view(session: SASession, row: Contract) -> ContractDetailView:
    lines = ContractLineRepository(session).list_for_contract(row.id, row.organization_id)
    allocated = allocated_by_contract_line(session, row.organization_id, row.id, lines)
    return ContractDetailView(
        contract=contract_view(row),
        lines=tuple(
            contract_line_view(line, allocated_quantity=allocated.get(line.id, Decimal("0")))
            for line in lines
        ),
    )


def purchase_order_view(row: PurchaseOrder) -> PurchaseOrderView:
    return PurchaseOrderView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        order_number=row.order_number,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        order_date=row.order_date,
        expected_delivery_date=row.expected_delivery_date,
        delivery_window_start_date=row.delivery_window_start_date,
        delivery_window_end_date=row.delivery_window_end_date,
        currency=row.currency,
        status=row.status,
        external_ref=row.external_ref,
        notes=row.notes,
        delivery_terms=row.delivery_terms,
        payment_terms=row.payment_terms,
        commercial_terms=row.commercial_terms,
        version=row.version,
        total_amount=Decimal(row.total_amount),
        submitted_at=row.submitted_at,
        submitted_by_id=row.submitted_by_id,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def purchase_order_line_view(row: PurchaseOrderLine) -> PurchaseOrderLineView:
    return PurchaseOrderLineView(
        id=row.id,
        purchase_order_id=row.purchase_order_id,
        line_number=row.line_number,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contract_line_id=row.contract_line_id,
        ordered_quantity=Decimal(row.ordered_quantity),
        unit_id=row.unit_id,
        unit_code_snapshot=row.unit_code_snapshot,
        unit_factor_snapshot=Decimal(row.unit_factor_snapshot),
        price_basis_quantity=Decimal(row.price_basis_quantity),
        price_basis_unit_id=row.price_basis_unit_id,
        price_basis_unit_code_snapshot=row.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(row.price_basis_unit_factor_snapshot),
        dimension_code=row.dimension_code,
        unit_price=Decimal(row.unit_price),
        line_amount=Decimal(row.line_amount),
        calculation_trace=dict(row.calculation_trace),
        expected_delivery_date=row.expected_delivery_date,
        commercial_terms=row.commercial_terms,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def purchase_order_detail_view(session: SASession, row: PurchaseOrder) -> PurchaseOrderDetailView:
    lines = PurchaseOrderLineRepository(session).list_for_order(row.id, row.organization_id)
    return PurchaseOrderDetailView(
        purchase_order=purchase_order_view(row),
        lines=tuple(purchase_order_line_view(line) for line in lines),
    )


def get_contract(session: SASession, contract_id: uuid.UUID, org_id: uuid.UUID) -> ContractView:
    row = ContractRepository(session).get_in_org(contract_id, org_id)
    if row is None:
        raise ContractNotFoundError()
    return contract_view(row)


def get_contract_detail(
    session: SASession, contract_id: uuid.UUID, org_id: uuid.UUID
) -> ContractDetailView:
    row = ContractRepository(session).get_in_org(contract_id, org_id)
    if row is None:
        raise ContractNotFoundError()
    return contract_detail_view(session, row)


def list_contracts(
    session: SASession,
    org_id: uuid.UUID,
    *,
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    contract_number: str | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ContractView]:
    if status is not None and status not in CONTRACT_STATUSES:
        raise ProcurementInvalidError("Unknown contract status filter.")
    rows = ContractRepository(session).list_in_org(
        org_id,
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
    return [contract_view(row) for row in rows]


def get_purchase_order(
    session: SASession, po_id: uuid.UUID, org_id: uuid.UUID
) -> PurchaseOrderView:
    row = PurchaseOrderRepository(session).get_in_org(po_id, org_id)
    if row is None:
        raise PurchaseOrderNotFoundError()
    return purchase_order_view(row)


def get_purchase_order_detail(
    session: SASession, po_id: uuid.UUID, org_id: uuid.UUID
) -> PurchaseOrderDetailView:
    row = PurchaseOrderRepository(session).get_in_org(po_id, org_id)
    if row is None:
        raise PurchaseOrderNotFoundError()
    return purchase_order_detail_view(session, row)


def list_purchase_orders(
    session: SASession,
    org_id: uuid.UUID,
    *,
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    order_number: str | None = None,
    contract_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PurchaseOrderView]:
    if status is not None and status not in PO_STATUSES:
        raise ProcurementInvalidError("Unknown purchase order status filter.")
    rows = PurchaseOrderRepository(session).list_in_org(
        org_id,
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
    return [purchase_order_view(row) for row in rows]
