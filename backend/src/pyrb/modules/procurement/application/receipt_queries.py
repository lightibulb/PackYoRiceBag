"""P3.4 purchase receipt read services. Org-scoped, read-only, bounded."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.inventory import (
    StockMovementView,
    get_lots_by_ids,
    list_movements_for_source,
)
from pyrb.modules.procurement.application.dto import (
    PurchaseReceiptMovementView,
    PurchaseReceiptView,
)
from pyrb.modules.procurement.domain.errors import (
    ProcurementInvalidError,
    PurchaseReceiptNotFoundError,
)
from pyrb.modules.procurement.domain.receipt_rules import RECEIPT_STATUSES
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    QualityDecisionRepository,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    WeighbridgeTicketRepository,
)


def _movement_view(row: StockMovementView) -> PurchaseReceiptMovementView:
    return PurchaseReceiptMovementView(
        id=row.id,
        transaction_id=row.transaction_id,
        movement_kind=row.movement_kind,
        location_id=row.location_id,
        lot_id=row.lot_id,
        quantity_delta=Decimal(row.quantity_delta),
        unit_code=row.unit_code,
        source_module=row.source_module,
        source_document_id=row.source_document_id,
        source_line_no=row.source_line_no,
        source_document_number=row.source_document_number,
        posted_at=row.posted_at,
        posted_by_id=row.posted_by_id,
    )


def receipt_view(
    row: PurchaseReceipt,
    *,
    lot_code: str | None = None,
    movements: tuple[PurchaseReceiptMovementView, ...] = (),
    source_ticket_status: str | None = None,
    quality_decision_authoritative: bool | None = None,
    source_evidence_valid: bool = False,
) -> PurchaseReceiptView:
    return PurchaseReceiptView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        receipt_number=row.receipt_number,
        status=row.status,
        receipt_date=row.receipt_date,
        supplier_party_id=row.supplier_party_id,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        purchase_order_line_id=row.purchase_order_line_id,
        contract_line_id=row.contract_line_id,
        gate_entry_id=row.gate_entry_id,
        weighbridge_ticket_id=row.weighbridge_ticket_id,
        quality_inspection_id=row.quality_inspection_id,
        quality_decision_id=row.quality_decision_id,
        quality_evaluation_id=row.quality_evaluation_id,
        specification_id=row.specification_id,
        warehouse_id=row.warehouse_id,
        location_id=row.location_id,
        lot_id=row.lot_id,
        inventory_transaction_id=row.inventory_transaction_id,
        inventory_movement_id=row.inventory_movement_id,
        physical_quantity=Decimal(row.physical_quantity),
        inventory_quantity=Decimal(row.inventory_quantity),
        quality_adjusted_quantity=Decimal(row.quality_adjusted_quantity),
        unit_code=row.unit_code,
        quality_snapshot=dict(row.quality_snapshot),
        notes=row.notes,
        version=row.version,
        posted_at=row.posted_at,
        posted_by_id=row.posted_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        reversed_at=row.reversed_at,
        reversed_by_id=row.reversed_by_id,
        reverse_reason=row.reverse_reason,
        reversal_transaction_id=row.reversal_transaction_id,
        reversal_movement_id=row.reversal_movement_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
        lot_code=lot_code,
        inventory_movements=movements,
        source_ticket_status=source_ticket_status,
        quality_decision_authoritative=quality_decision_authoritative,
        source_evidence_valid=source_evidence_valid,
    )


def _with_inventory(
    session: SASession,
    org_id: uuid.UUID,
    rows: list[PurchaseReceipt],
    *,
    include_movements: bool,
) -> list[PurchaseReceiptView]:
    lot_ids = {row.lot_id for row in rows if row.lot_id is not None}
    lots = get_lots_by_ids(session, org_id, lot_ids) if lot_ids else {}
    tickets = WeighbridgeTicketRepository(session).get_by_ids(
        org_id, {row.weighbridge_ticket_id for row in rows}
    )
    decisions = QualityDecisionRepository(session).get_by_ids(
        {row.quality_decision_id for row in rows}, org_id
    )
    views: list[PurchaseReceiptView] = []
    for row in rows:
        lot = None if row.lot_id is None else lots.get(row.lot_id)
        ticket = tickets.get(row.weighbridge_ticket_id)
        decision = decisions.get(row.quality_decision_id)
        ticket_status = None if ticket is None else ticket.status
        decision_authoritative = None
        if decision is not None:
            decision_authoritative = bool(
                decision.is_authoritative and decision.superseded_at is None
            )
        source_valid = bool(
            ticket is not None
            and ticket.status == "finalized"
            and ticket.voided_at is None
            and decision is not None
            and decision_authoritative is True
            and decision.outcome in ("accepted", "conditionally_accepted")
        )
        movements: tuple[PurchaseReceiptMovementView, ...] = ()
        if include_movements:
            movements = tuple(
                _movement_view(movement)
                for movement in list_movements_for_source(
                    session,
                    org_id,
                    source_module="procurement",
                    source_document_id=row.id,
                )
            )
        views.append(
            receipt_view(
                row,
                lot_code=None if lot is None else lot.lot_code,
                movements=movements,
                source_ticket_status=ticket_status,
                quality_decision_authoritative=decision_authoritative,
                source_evidence_valid=source_valid,
            )
        )
    return views


def get_receipt(
    session: SASession, receipt_id: uuid.UUID, org_id: uuid.UUID
) -> PurchaseReceiptView:
    row = PurchaseReceiptRepository(session).get_in_org(receipt_id, org_id)
    if row is None:
        raise PurchaseReceiptNotFoundError()
    return _with_inventory(session, org_id, [row], include_movements=True)[0]


def list_receipts(
    session: SASession,
    org_id: uuid.UUID,
    *,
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
    statuses: tuple[str, ...] | None = None,
    receipt_number: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PurchaseReceiptView]:
    if status is not None and status not in RECEIPT_STATUSES:
        raise ProcurementInvalidError("Unknown purchase receipt status filter.")
    if statuses is not None and set(statuses) - RECEIPT_STATUSES:
        raise ProcurementInvalidError("Unknown purchase receipt status filter.")
    rows = PurchaseReceiptRepository(session).list_in_org(
        org_id,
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
        statuses=statuses,
        receipt_number=receipt_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return _with_inventory(session, org_id, rows, include_movements=False)
