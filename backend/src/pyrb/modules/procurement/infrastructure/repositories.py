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
from pyrb.modules.procurement.infrastructure.quality_models import QualityInspection
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeStation,
    WeighbridgeTicket,
    WeighmentEvent,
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


# --- P3.2: gate entries, weighbridge stations, tickets, and measurements ---


class WeighbridgeStationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, station_id: uuid.UUID, org_id: uuid.UUID) -> WeighbridgeStation | None:
        stmt = select(WeighbridgeStation).where(
            WeighbridgeStation.id == station_id,
            WeighbridgeStation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, station_id: uuid.UUID, org_id: uuid.UUID) -> WeighbridgeStation | None:
        stmt = (
            select(WeighbridgeStation)
            .where(
                WeighbridgeStation.id == station_id,
                WeighbridgeStation.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_code(self, org_id: uuid.UUID, code: str) -> WeighbridgeStation | None:
        stmt = select(WeighbridgeStation).where(
            WeighbridgeStation.organization_id == org_id,
            WeighbridgeStation.code == code,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: WeighbridgeStation) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
        is_active: bool | None = None,
        code: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WeighbridgeStation]:
        stmt: Select[Any] = select(WeighbridgeStation).where(
            WeighbridgeStation.organization_id == org_id
        )
        if branch_id is not None:
            stmt = stmt.where(WeighbridgeStation.branch_id == branch_id)
        if is_active is not None:
            stmt = stmt.where(WeighbridgeStation.is_active.is_(is_active))
        if code is not None:
            stmt = stmt.where(WeighbridgeStation.code == code)
        stmt = stmt.order_by(WeighbridgeStation.created_at.desc(), WeighbridgeStation.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class GateEntryRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, gate_entry_id: uuid.UUID, org_id: uuid.UUID) -> GateEntry | None:
        stmt = select(GateEntry).where(
            GateEntry.id == gate_entry_id,
            GateEntry.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, gate_entry_id: uuid.UUID, org_id: uuid.UUID) -> GateEntry | None:
        stmt = (
            select(GateEntry)
            .where(
                GateEntry.id == gate_entry_id,
                GateEntry.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_vehicle(
        self,
        org_id: uuid.UUID,
        branch_id: uuid.UUID,
        vehicle_registration_normalized: str,
    ) -> GateEntry | None:
        stmt = select(GateEntry).where(
            GateEntry.organization_id == org_id,
            GateEntry.branch_id == branch_id,
            GateEntry.vehicle_registration_normalized == vehicle_registration_normalized,
            GateEntry.status.notin_(("departed", "cancelled")),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: GateEntry) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
        supplier_party_id: uuid.UUID | None = None,
        transporter_party_id: uuid.UUID | None = None,
        status: str | None = None,
        statuses: tuple[str, ...] | None = None,
        gate_entry_number: str | None = None,
        vehicle_registration_normalized: str | None = None,
        contract_id: uuid.UUID | None = None,
        purchase_order_id: uuid.UUID | None = None,
        arrival_from: Any = None,
        arrival_to: Any = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[GateEntry]:
        stmt: Select[Any] = select(GateEntry).where(GateEntry.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(GateEntry.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(GateEntry.supplier_party_id == supplier_party_id)
        if transporter_party_id is not None:
            stmt = stmt.where(GateEntry.transporter_party_id == transporter_party_id)
        if status is not None:
            stmt = stmt.where(GateEntry.status == status)
        if statuses is not None:
            stmt = stmt.where(GateEntry.status.in_(statuses))
        if gate_entry_number is not None:
            stmt = stmt.where(GateEntry.gate_entry_number == gate_entry_number)
        if vehicle_registration_normalized is not None:
            stmt = stmt.where(
                GateEntry.vehicle_registration_normalized == vehicle_registration_normalized
            )
        if contract_id is not None:
            stmt = stmt.where(GateEntry.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(GateEntry.purchase_order_id == purchase_order_id)
        if arrival_from is not None:
            stmt = stmt.where(GateEntry.arrival_at >= arrival_from)
        if arrival_to is not None:
            stmt = stmt.where(GateEntry.arrival_at < arrival_to)
        stmt = stmt.order_by(GateEntry.arrival_at.desc(), GateEntry.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def list_incomplete_in_org(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[GateEntry]:
        """Departed or cancelled visits without a currently finalized ticket."""
        finalized_exists = (
            select(WeighbridgeTicket.id)
            .where(
                WeighbridgeTicket.organization_id == org_id,
                WeighbridgeTicket.gate_entry_id == GateEntry.id,
                WeighbridgeTicket.status == "finalized",
            )
            .exists()
        )
        stmt: Select[Any] = select(GateEntry).where(
            GateEntry.organization_id == org_id,
            GateEntry.status.in_(("departed", "cancelled")),
            ~finalized_exists,
        )
        if branch_id is not None:
            stmt = stmt.where(GateEntry.branch_id == branch_id)
        stmt = stmt.order_by(GateEntry.arrival_at.desc(), GateEntry.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class WeighbridgeTicketRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, ticket_id: uuid.UUID, org_id: uuid.UUID) -> WeighbridgeTicket | None:
        stmt = select(WeighbridgeTicket).where(
            WeighbridgeTicket.id == ticket_id,
            WeighbridgeTicket.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_ids(
        self, org_id: uuid.UUID, ticket_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> dict[uuid.UUID, WeighbridgeTicket]:
        ordered = sorted(set(ticket_ids))
        if not ordered:
            return {}
        stmt = select(WeighbridgeTicket).where(
            WeighbridgeTicket.organization_id == org_id,
            WeighbridgeTicket.id.in_(ordered),
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def get_for_update(self, ticket_id: uuid.UUID, org_id: uuid.UUID) -> WeighbridgeTicket | None:
        stmt = (
            select(WeighbridgeTicket)
            .where(
                WeighbridgeTicket.id == ticket_id,
                WeighbridgeTicket.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_gate_entry(
        self, gate_entry_id: uuid.UUID, org_id: uuid.UUID
    ) -> WeighbridgeTicket | None:
        stmt = select(WeighbridgeTicket).where(
            WeighbridgeTicket.organization_id == org_id,
            WeighbridgeTicket.gate_entry_id == gate_entry_id,
            WeighbridgeTicket.status != "voided",
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def replacement_for_source(
        self, source_ticket_id: uuid.UUID, org_id: uuid.UUID
    ) -> WeighbridgeTicket | None:
        stmt = select(WeighbridgeTicket).where(
            WeighbridgeTicket.organization_id == org_id,
            WeighbridgeTicket.replaces_ticket_id == source_ticket_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: WeighbridgeTicket) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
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
        statuses: tuple[str, ...] | None = None,
        arrival_from: Any = None,
        arrival_to: Any = None,
        finalized_from: Any = None,
        finalized_to: Any = None,
        voided_from: Any = None,
        voided_to: Any = None,
        exclude_active_inspection: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WeighbridgeTicket]:
        stmt: Select[Any] = (
            select(WeighbridgeTicket)
            .join(
                GateEntry,
                (GateEntry.id == WeighbridgeTicket.gate_entry_id)
                & (GateEntry.organization_id == WeighbridgeTicket.organization_id),
            )
            .where(WeighbridgeTicket.organization_id == org_id)
        )
        if branch_id is not None:
            stmt = stmt.where(WeighbridgeTicket.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(GateEntry.supplier_party_id == supplier_party_id)
        if vehicle_registration_normalized is not None:
            stmt = stmt.where(
                GateEntry.vehicle_registration_normalized == vehicle_registration_normalized
            )
        if gate_entry_id is not None:
            stmt = stmt.where(WeighbridgeTicket.gate_entry_id == gate_entry_id)
        if gate_entry_number is not None:
            stmt = stmt.where(GateEntry.gate_entry_number == gate_entry_number)
        if ticket_number is not None:
            stmt = stmt.where(WeighbridgeTicket.ticket_number == ticket_number)
        if contract_id is not None:
            stmt = stmt.where(GateEntry.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(GateEntry.purchase_order_id == purchase_order_id)
        if station_id is not None:
            stmt = stmt.where(WeighbridgeTicket.station_id == station_id)
        if status is not None:
            stmt = stmt.where(WeighbridgeTicket.status == status)
        if statuses is not None:
            stmt = stmt.where(WeighbridgeTicket.status.in_(statuses))
        if arrival_from is not None:
            stmt = stmt.where(GateEntry.arrival_at >= arrival_from)
        if arrival_to is not None:
            stmt = stmt.where(GateEntry.arrival_at < arrival_to)
        if finalized_from is not None:
            stmt = stmt.where(WeighbridgeTicket.finalized_at >= finalized_from)
        if finalized_to is not None:
            stmt = stmt.where(WeighbridgeTicket.finalized_at < finalized_to)
        if voided_from is not None:
            stmt = stmt.where(WeighbridgeTicket.voided_at >= voided_from)
        if voided_to is not None:
            stmt = stmt.where(WeighbridgeTicket.voided_at < voided_to)
        if exclude_active_inspection:
            active_inspection = (
                select(QualityInspection.id)
                .where(
                    QualityInspection.organization_id == org_id,
                    QualityInspection.weighbridge_ticket_id == WeighbridgeTicket.id,
                    QualityInspection.status.notin_(("superseded", "voided")),
                )
                .exists()
            )
            stmt = stmt.where(~active_inspection)
        stmt = stmt.order_by(WeighbridgeTicket.created_at.desc(), WeighbridgeTicket.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class WeighmentEventRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, event_id: uuid.UUID, org_id: uuid.UUID) -> WeighmentEvent | None:
        stmt = select(WeighmentEvent).where(
            WeighmentEvent.id == event_id,
            WeighmentEvent.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_ticket(
        self,
        ticket_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[WeighmentEvent]:
        stmt = (
            select(WeighmentEvent)
            .where(
                WeighmentEvent.ticket_id == ticket_id,
                WeighmentEvent.organization_id == org_id,
            )
            .order_by(WeighmentEvent.sequence_no)
            .offset(offset)
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.execute(stmt).scalars().all())

    def get_in_ticket(
        self, event_id: uuid.UUID, ticket_id: uuid.UUID, org_id: uuid.UUID
    ) -> WeighmentEvent | None:
        stmt = select(WeighmentEvent).where(
            WeighmentEvent.id == event_id,
            WeighmentEvent.ticket_id == ticket_id,
            WeighmentEvent.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_role(
        self, ticket_id: uuid.UUID, role: str, org_id: uuid.UUID
    ) -> WeighmentEvent | None:
        stmt = select(WeighmentEvent).where(
            WeighmentEvent.ticket_id == ticket_id,
            WeighmentEvent.measurement_role == role,
            WeighmentEvent.organization_id == org_id,
            WeighmentEvent.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_roles(self, ticket_id: uuid.UUID, org_id: uuid.UUID) -> set[str]:
        stmt = select(WeighmentEvent.measurement_role).where(
            WeighmentEvent.ticket_id == ticket_id,
            WeighmentEvent.organization_id == org_id,
            WeighmentEvent.is_active.is_(True),
        )
        return {row[0] for row in self._session.execute(stmt).all()}

    def next_sequence_no(self, ticket_id: uuid.UUID, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(WeighmentEvent.sequence_no), 0)).where(
            WeighmentEvent.ticket_id == ticket_id,
            WeighmentEvent.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: WeighmentEvent) -> None:
        self._session.add(row)
