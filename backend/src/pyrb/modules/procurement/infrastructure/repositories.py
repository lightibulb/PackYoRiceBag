"""Procurement repositories. Named-intent, org-scoped, NEVER committing.

Locking convention (ADR-009):
- organization FOR SHARE via require_active_organization first;
- contract allocation operations serialize on a transaction advisory lock keyed
  by contract id, then lock the contract row FOR UPDATE before re-checking;
- draft line/document mutations lock the parent row FOR UPDATE with
  populate_existing=True.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, func, select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.domain.rules import CONSUMING_PO_STATUSES
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    ContractRevision,
    IdempotencyRecord,
    PurchaseOrder,
    PurchaseOrderLine,
)


def lock_contract_allocation(session: SASession, contract_id: uuid.UUID) -> None:
    """Serialize contract allocation/amendment for one contract (txn-scoped)."""
    key = f"procurement.contract:{contract_id}"
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": key},
    )


class ContractRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, contract_id: uuid.UUID, org_id: uuid.UUID) -> Contract | None:
        stmt = select(Contract).where(
            Contract.id == contract_id, Contract.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, contract_id: uuid.UUID, org_id: uuid.UUID) -> Contract | None:
        stmt = (
            select(Contract)
            .where(Contract.id == contract_id, Contract.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: Contract) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        supplier_party_id: uuid.UUID | None = None,
        status: str | None = None,
        contract_number: str | None = None,
        branch_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        date_from: Any = None,
        date_to: Any = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Contract]:
        stmt: Select[Any] = select(Contract).where(Contract.organization_id == org_id)
        if supplier_party_id is not None:
            stmt = stmt.where(Contract.supplier_party_id == supplier_party_id)
        if status is not None:
            stmt = stmt.where(Contract.status == status)
        if contract_number is not None:
            stmt = stmt.where(Contract.contract_number == contract_number)
        if branch_id is not None:
            stmt = stmt.where(Contract.branch_id == branch_id)
        if product_id is not None:
            stmt = stmt.where(
                Contract.id.in_(
                    select(ContractLine.contract_id).where(
                        ContractLine.organization_id == org_id,
                        ContractLine.product_id == product_id,
                    )
                )
            )
        if date_from is not None:
            stmt = stmt.where(Contract.contract_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Contract.contract_date <= date_to)
        stmt = stmt.order_by(Contract.created_at.desc(), Contract.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class ContractLineRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_contract(self, contract_id: uuid.UUID, org_id: uuid.UUID) -> list[ContractLine]:
        stmt = (
            select(ContractLine)
            .where(
                ContractLine.contract_id == contract_id,
                ContractLine.organization_id == org_id,
            )
            .order_by(ContractLine.line_number)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_in_contract(
        self,
        line_id: uuid.UUID,
        contract_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> ContractLine | None:
        stmt = select(ContractLine).where(
            ContractLine.id == line_id,
            ContractLine.contract_id == contract_id,
            ContractLine.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self,
        line_id: uuid.UUID,
        contract_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> ContractLine | None:
        stmt = (
            select(ContractLine)
            .where(
                ContractLine.id == line_id,
                ContractLine.contract_id == contract_id,
                ContractLine.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def by_ids(self, org_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, ContractLine]:
        if not ids:
            return {}
        stmt = select(ContractLine).where(
            ContractLine.organization_id == org_id, ContractLine.id.in_(ids)
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def next_line_number(self, contract_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(ContractLine.line_number), 0)).where(
            ContractLine.contract_id == contract_id
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: ContractLine) -> None:
        self._session.add(row)

    def delete(self, row: ContractLine) -> None:
        self._session.delete(row)


class ContractRevisionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def add(self, row: ContractRevision) -> None:
        self._session.add(row)

    def list_for_contract(
        self, contract_id: uuid.UUID, org_id: uuid.UUID
    ) -> list[ContractRevision]:
        stmt = (
            select(ContractRevision)
            .where(
                ContractRevision.contract_id == contract_id,
                ContractRevision.organization_id == org_id,
            )
            .order_by(ContractRevision.revision_no)
        )
        return list(self._session.execute(stmt).scalars().all())


class PurchaseOrderRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, po_id: uuid.UUID, org_id: uuid.UUID) -> PurchaseOrder | None:
        stmt = select(PurchaseOrder).where(
            PurchaseOrder.id == po_id, PurchaseOrder.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, po_id: uuid.UUID, org_id: uuid.UUID) -> PurchaseOrder | None:
        stmt = (
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po_id, PurchaseOrder.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: PurchaseOrder) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        supplier_party_id: uuid.UUID | None = None,
        status: str | None = None,
        order_number: str | None = None,
        contract_id: uuid.UUID | None = None,
        branch_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        date_from: Any = None,
        date_to: Any = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PurchaseOrder]:
        stmt: Select[Any] = select(PurchaseOrder).where(PurchaseOrder.organization_id == org_id)
        if supplier_party_id is not None:
            stmt = stmt.where(PurchaseOrder.supplier_party_id == supplier_party_id)
        if status is not None:
            stmt = stmt.where(PurchaseOrder.status == status)
        if order_number is not None:
            stmt = stmt.where(PurchaseOrder.order_number == order_number)
        if contract_id is not None:
            stmt = stmt.where(PurchaseOrder.contract_id == contract_id)
        if branch_id is not None:
            stmt = stmt.where(PurchaseOrder.branch_id == branch_id)
        if product_id is not None:
            stmt = stmt.where(
                PurchaseOrder.id.in_(
                    select(PurchaseOrderLine.purchase_order_id).where(
                        PurchaseOrderLine.organization_id == org_id,
                        PurchaseOrderLine.product_id == product_id,
                    )
                )
            )
        if date_from is not None:
            stmt = stmt.where(PurchaseOrder.order_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(PurchaseOrder.order_date <= date_to)
        stmt = stmt.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class PurchaseOrderLineRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_order(self, po_id: uuid.UUID, org_id: uuid.UUID) -> list[PurchaseOrderLine]:
        stmt = (
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.purchase_order_id == po_id,
                PurchaseOrderLine.organization_id == org_id,
            )
            .order_by(PurchaseOrderLine.line_number)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_in_order(
        self,
        line_id: uuid.UUID,
        po_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> PurchaseOrderLine | None:
        stmt = select(PurchaseOrderLine).where(
            PurchaseOrderLine.id == line_id,
            PurchaseOrderLine.purchase_order_id == po_id,
            PurchaseOrderLine.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self,
        line_id: uuid.UUID,
        po_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> PurchaseOrderLine | None:
        stmt = (
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.id == line_id,
                PurchaseOrderLine.purchase_order_id == po_id,
                PurchaseOrderLine.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def next_line_number(self, po_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(PurchaseOrderLine.line_number), 0)).where(
            PurchaseOrderLine.purchase_order_id == po_id
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def consuming_for_contract(
        self,
        org_id: uuid.UUID,
        contract_id: uuid.UUID,
    ) -> list[PurchaseOrderLine]:
        """All lines of approved/issued orders linked to this contract."""
        stmt = (
            select(PurchaseOrderLine)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
            )
            .where(
                PurchaseOrder.organization_id == org_id,
                PurchaseOrder.contract_id == contract_id,
                PurchaseOrder.status.in_(tuple(sorted(CONSUMING_PO_STATUSES))),
            )
            .order_by(PurchaseOrderLine.created_at, PurchaseOrderLine.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: PurchaseOrderLine) -> None:
        self._session.add(row)

    def delete(self, row: PurchaseOrderLine) -> None:
        self._session.delete(row)


class DocumentSequenceRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def next_number(
        self,
        organization_id: uuid.UUID,
        document_type: str,
        period_key: str,
    ) -> int:
        """Atomic increment in the caller's transaction.

        PostgreSQL rolls the counter back with a rolled-back transaction, and a
        committed sequence is never reused (including cancelled documents).
        """
        stmt = text(
            "INSERT INTO procurement.document_sequence AS seq "
            "(organization_id, document_type, period_key, next_value) "
            "VALUES (:org_id, :document_type, :period_key, 1) "
            "ON CONFLICT (organization_id, document_type, period_key) "
            "DO UPDATE SET next_value = seq.next_value + 1 "
            "RETURNING next_value"
        )
        value = int(
            self._session.execute(
                stmt,
                {
                    "org_id": organization_id,
                    "document_type": document_type,
                    "period_key": period_key,
                },
            ).scalar_one()
        )
        return value


class IdempotencyRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def find(
        self,
        org_id: uuid.UUID,
        operation: str,
        key: str,
    ) -> IdempotencyRecord | None:
        stmt = select(IdempotencyRecord).where(
            IdempotencyRecord.organization_id == org_id,
            IdempotencyRecord.operation == operation,
            IdempotencyRecord.idempotency_key == key,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: IdempotencyRecord) -> None:
        self._session.add(row)
