"""Purchase receipt repositories. Named-intent, org-scoped, NEVER committing."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.domain.receipt_rules import (
    RECEIPT_ACTIVE_STATUSES,
    RECEIPT_STATUS_POSTED,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt


class PurchaseReceiptRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, receipt_id: uuid.UUID, org_id: uuid.UUID) -> PurchaseReceipt | None:
        stmt = select(PurchaseReceipt).where(
            PurchaseReceipt.id == receipt_id,
            PurchaseReceipt.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, receipt_id: uuid.UUID, org_id: uuid.UUID) -> PurchaseReceipt | None:
        stmt = (
            select(PurchaseReceipt)
            .where(
                PurchaseReceipt.id == receipt_id,
                PurchaseReceipt.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_gate(
        self, gate_entry_id: uuid.UUID, org_id: uuid.UUID
    ) -> PurchaseReceipt | None:
        stmt = select(PurchaseReceipt).where(
            PurchaseReceipt.organization_id == org_id,
            PurchaseReceipt.gate_entry_id == gate_entry_id,
            PurchaseReceipt.status.in_(tuple(sorted(RECEIPT_ACTIVE_STATUSES))),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_ticket(self, ticket_id: uuid.UUID, org_id: uuid.UUID) -> PurchaseReceipt | None:
        stmt = select(PurchaseReceipt).where(
            PurchaseReceipt.organization_id == org_id,
            PurchaseReceipt.weighbridge_ticket_id == ticket_id,
            PurchaseReceipt.status.in_(tuple(sorted(RECEIPT_ACTIVE_STATUSES))),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_decision(
        self, decision_id: uuid.UUID, org_id: uuid.UUID
    ) -> PurchaseReceipt | None:
        stmt = select(PurchaseReceipt).where(
            PurchaseReceipt.organization_id == org_id,
            PurchaseReceipt.quality_decision_id == decision_id,
            PurchaseReceipt.status.in_(tuple(sorted(RECEIPT_ACTIVE_STATUSES))),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: PurchaseReceipt) -> None:
        self._session.add(row)

    def has_posted_for_purchase_order(
        self, org_id: uuid.UUID, purchase_order_id: uuid.UUID
    ) -> bool:
        exists = (
            select(PurchaseReceipt.id)
            .where(
                PurchaseReceipt.organization_id == org_id,
                PurchaseReceipt.purchase_order_id == purchase_order_id,
                PurchaseReceipt.status == RECEIPT_STATUS_POSTED,
            )
            .exists()
        )
        return bool(self._session.execute(select(exists)).scalar_one())

    def has_posted_for_contract(self, org_id: uuid.UUID, contract_id: uuid.UUID) -> bool:
        exists = (
            select(PurchaseReceipt.id)
            .where(
                PurchaseReceipt.organization_id == org_id,
                PurchaseReceipt.contract_id == contract_id,
                PurchaseReceipt.status == RECEIPT_STATUS_POSTED,
            )
            .exists()
        )
        return bool(self._session.execute(select(exists)).scalar_one())

    def list_in_org(
        self,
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
    ) -> list[PurchaseReceipt]:
        stmt: Select[Any] = select(PurchaseReceipt).where(PurchaseReceipt.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(PurchaseReceipt.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(PurchaseReceipt.supplier_party_id == supplier_party_id)
        if contract_id is not None:
            stmt = stmt.where(PurchaseReceipt.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(PurchaseReceipt.purchase_order_id == purchase_order_id)
        if purchase_order_line_id is not None:
            stmt = stmt.where(PurchaseReceipt.purchase_order_line_id == purchase_order_line_id)
        if gate_entry_id is not None:
            stmt = stmt.where(PurchaseReceipt.gate_entry_id == gate_entry_id)
        if weighbridge_ticket_id is not None:
            stmt = stmt.where(PurchaseReceipt.weighbridge_ticket_id == weighbridge_ticket_id)
        if quality_inspection_id is not None:
            stmt = stmt.where(PurchaseReceipt.quality_inspection_id == quality_inspection_id)
        if product_id is not None:
            stmt = stmt.where(PurchaseReceipt.product_id == product_id)
        if warehouse_id is not None:
            stmt = stmt.where(PurchaseReceipt.warehouse_id == warehouse_id)
        if location_id is not None:
            stmt = stmt.where(PurchaseReceipt.location_id == location_id)
        if lot_id is not None:
            stmt = stmt.where(PurchaseReceipt.lot_id == lot_id)
        if inventory_transaction_id is not None:
            stmt = stmt.where(
                or_(
                    PurchaseReceipt.inventory_transaction_id == inventory_transaction_id,
                    PurchaseReceipt.reversal_transaction_id == inventory_transaction_id,
                )
            )
        if inventory_movement_id is not None:
            stmt = stmt.where(
                or_(
                    PurchaseReceipt.inventory_movement_id == inventory_movement_id,
                    PurchaseReceipt.reversal_movement_id == inventory_movement_id,
                )
            )
        if status is not None:
            stmt = stmt.where(PurchaseReceipt.status == status)
        if statuses is not None:
            stmt = stmt.where(PurchaseReceipt.status.in_(statuses))
        if receipt_number is not None:
            stmt = stmt.where(PurchaseReceipt.receipt_number == receipt_number)
        if date_from is not None:
            stmt = stmt.where(PurchaseReceipt.receipt_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(PurchaseReceipt.receipt_date <= date_to)
        stmt = stmt.order_by(
            PurchaseReceipt.created_at.desc(),
            PurchaseReceipt.id.desc(),
        )
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def list_for_contract_deliveries(
        self,
        org_id: uuid.UUID,
        contract_id: uuid.UUID,
        *,
        statuses: tuple[str, ...] = ("posted", "reversed"),
    ) -> list[PurchaseReceipt]:
        stmt = (
            select(PurchaseReceipt)
            .where(
                PurchaseReceipt.organization_id == org_id,
                PurchaseReceipt.contract_id == contract_id,
                PurchaseReceipt.status.in_(statuses),
            )
            .order_by(
                PurchaseReceipt.receipt_date,
                PurchaseReceipt.receipt_number,
                PurchaseReceipt.id,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def received_kg_by_po_lines(
        self, org_id: uuid.UUID, line_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> dict[uuid.UUID, Decimal]:
        ordered = sorted(set(line_ids))
        if not ordered:
            return {}
        stmt = (
            select(
                PurchaseReceipt.purchase_order_line_id,
                func.coalesce(func.sum(PurchaseReceipt.physical_quantity), 0),
            )
            .where(
                PurchaseReceipt.organization_id == org_id,
                PurchaseReceipt.status == RECEIPT_STATUS_POSTED,
                PurchaseReceipt.purchase_order_line_id.in_(ordered),
            )
            .group_by(PurchaseReceipt.purchase_order_line_id)
        )
        out: dict[uuid.UUID, Decimal] = {}
        for row in self._session.execute(stmt).all():
            if row[0] is not None:
                out[row[0]] = Decimal(row[1])
        return out

    def received_kg_by_contract_lines(
        self, org_id: uuid.UUID, line_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> dict[uuid.UUID, Decimal]:
        ordered = sorted(set(line_ids))
        if not ordered:
            return {}
        stmt = (
            select(
                PurchaseReceipt.contract_line_id,
                func.coalesce(func.sum(PurchaseReceipt.physical_quantity), 0),
            )
            .where(
                PurchaseReceipt.organization_id == org_id,
                PurchaseReceipt.status == RECEIPT_STATUS_POSTED,
                PurchaseReceipt.contract_line_id.in_(ordered),
            )
            .group_by(PurchaseReceipt.contract_line_id)
        )
        out: dict[uuid.UUID, Decimal] = {}
        for row in self._session.execute(stmt).all():
            if row[0] is not None:
                out[row[0]] = Decimal(row[1])
        return out

    def list_for_reconciliation_scope(
        self,
        org_id: uuid.UUID,
        *,
        scope_type: str,
        purchase_order_id: uuid.UUID | None,
        contract_id: uuid.UUID | None,
        lock: bool = False,
    ) -> list[PurchaseReceipt]:
        stmt: Select[Any] = select(PurchaseReceipt).where(
            PurchaseReceipt.organization_id == org_id,
            PurchaseReceipt.status.in_(("posted", "reversed")),
        )
        if scope_type == "purchase_order":
            stmt = stmt.where(PurchaseReceipt.purchase_order_id == purchase_order_id)
        else:
            stmt = stmt.where(
                PurchaseReceipt.contract_id == contract_id,
                PurchaseReceipt.purchase_order_id.is_(None),
            )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
            stmt = stmt.order_by(PurchaseReceipt.id)
        else:
            stmt = stmt.order_by(
                PurchaseReceipt.receipt_date,
                PurchaseReceipt.receipt_number,
                PurchaseReceipt.id,
            )
        return list(self._session.execute(stmt).scalars().all())
