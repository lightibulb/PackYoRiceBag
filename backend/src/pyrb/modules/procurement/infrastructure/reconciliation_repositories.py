"""P3.5 reconciliation and settlement repositories. Org-scoped, never commit."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.domain.reconciliation_rules import (
    RECONCILIATION_STATUS_APPROVED,
    RECONCILIATION_STATUS_CALCULATED,
    RECONCILIATION_STATUS_DRAFT,
    SETTLEMENT_STATUS_PREPARED,
)
from pyrb.modules.procurement.infrastructure.reconciliation_models import (
    Reconciliation,
    ReconciliationAdjustment,
    ReconciliationCalculation,
    ReconciliationDiscrepancy,
    ReconciliationLine,
    ReconciliationReceipt,
    SettlementPreparation,
)


class ReconciliationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, reconciliation_id: uuid.UUID, org_id: uuid.UUID) -> Reconciliation | None:
        stmt = select(Reconciliation).where(
            Reconciliation.id == reconciliation_id,
            Reconciliation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self, reconciliation_id: uuid.UUID, org_id: uuid.UUID
    ) -> Reconciliation | None:
        stmt = (
            select(Reconciliation)
            .where(
                Reconciliation.id == reconciliation_id,
                Reconciliation.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_po(self, org_id: uuid.UUID, po_id: uuid.UUID) -> Reconciliation | None:
        stmt = select(Reconciliation).where(
            Reconciliation.organization_id == org_id,
            Reconciliation.purchase_order_id == po_id,
            Reconciliation.scope_type == "purchase_order",
            Reconciliation.status.in_(
                (
                    RECONCILIATION_STATUS_DRAFT,
                    RECONCILIATION_STATUS_CALCULATED,
                    RECONCILIATION_STATUS_APPROVED,
                )
            ),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_contract(
        self, org_id: uuid.UUID, contract_id: uuid.UUID
    ) -> Reconciliation | None:
        stmt = select(Reconciliation).where(
            Reconciliation.organization_id == org_id,
            Reconciliation.contract_id == contract_id,
            Reconciliation.scope_type == "contract",
            Reconciliation.status.in_(
                (
                    RECONCILIATION_STATUS_DRAFT,
                    RECONCILIATION_STATUS_CALCULATED,
                    RECONCILIATION_STATUS_APPROVED,
                )
            ),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: Reconciliation) -> None:
        self._session.add(row)

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
        supplier_party_id: uuid.UUID | None = None,
        contract_id: uuid.UUID | None = None,
        purchase_order_id: uuid.UUID | None = None,
        scope_type: str | None = None,
        status: str | None = None,
        statuses: tuple[str, ...] | None = None,
        reconciliation_number: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int | None = 50,
        offset: int = 0,
    ) -> list[Reconciliation]:
        stmt: Select[Any] = select(Reconciliation).where(Reconciliation.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(Reconciliation.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(Reconciliation.supplier_party_id == supplier_party_id)
        if contract_id is not None:
            stmt = stmt.where(Reconciliation.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(Reconciliation.purchase_order_id == purchase_order_id)
        if scope_type is not None:
            stmt = stmt.where(Reconciliation.scope_type == scope_type)
        if status is not None:
            stmt = stmt.where(Reconciliation.status == status)
        if statuses is not None:
            stmt = stmt.where(Reconciliation.status.in_(statuses))
        if reconciliation_number is not None:
            stmt = stmt.where(Reconciliation.reconciliation_number == reconciliation_number)
        if date_from is not None:
            stmt = stmt.where(Reconciliation.reconciliation_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Reconciliation.reconciliation_date <= date_to)
        stmt = stmt.order_by(Reconciliation.created_at.desc(), Reconciliation.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        if offset:
            stmt = stmt.offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class ReconciliationCalculationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(
        self, calculation_id: uuid.UUID, org_id: uuid.UUID
    ) -> ReconciliationCalculation | None:
        stmt = select(ReconciliationCalculation).where(
            ReconciliationCalculation.id == calculation_id,
            ReconciliationCalculation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def latest_for_reconciliation(
        self, org_id: uuid.UUID, reconciliation_id: uuid.UUID
    ) -> ReconciliationCalculation | None:
        stmt = (
            select(ReconciliationCalculation)
            .where(
                ReconciliationCalculation.organization_id == org_id,
                ReconciliationCalculation.reconciliation_id == reconciliation_id,
            )
            .order_by(ReconciliationCalculation.version_no.desc())
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_reconciliation(
        self,
        org_id: uuid.UUID,
        reconciliation_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ReconciliationCalculation]:
        stmt = (
            select(ReconciliationCalculation)
            .where(
                ReconciliationCalculation.organization_id == org_id,
                ReconciliationCalculation.reconciliation_id == reconciliation_id,
            )
            .order_by(ReconciliationCalculation.version_no.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_for_reconciliations(
        self, org_id: uuid.UUID, reconciliation_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> list[ReconciliationCalculation]:
        ordered = sorted(set(reconciliation_ids))
        if not ordered:
            return []
        stmt = (
            select(ReconciliationCalculation)
            .where(
                ReconciliationCalculation.organization_id == org_id,
                ReconciliationCalculation.reconciliation_id.in_(ordered),
            )
            .order_by(
                ReconciliationCalculation.reconciliation_id,
                ReconciliationCalculation.version_no.desc(),
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ReconciliationCalculation) -> None:
        self._session.add(row)


class ReconciliationLineRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_calculation(
        self, org_id: uuid.UUID, calculation_id: uuid.UUID
    ) -> list[ReconciliationLine]:
        stmt = (
            select(ReconciliationLine)
            .where(
                ReconciliationLine.organization_id == org_id,
                ReconciliationLine.calculation_id == calculation_id,
            )
            .order_by(ReconciliationLine.line_sequence)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_for_calculations(
        self, org_id: uuid.UUID, calculation_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> list[ReconciliationLine]:
        ordered = sorted(set(calculation_ids))
        if not ordered:
            return []
        stmt = (
            select(ReconciliationLine)
            .where(
                ReconciliationLine.organization_id == org_id,
                ReconciliationLine.calculation_id.in_(ordered),
            )
            .order_by(ReconciliationLine.calculation_id, ReconciliationLine.line_sequence)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ReconciliationLine) -> None:
        self._session.add(row)


class ReconciliationReceiptRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_calculation(
        self, org_id: uuid.UUID, calculation_id: uuid.UUID
    ) -> list[ReconciliationReceipt]:
        stmt = (
            select(ReconciliationReceipt)
            .where(
                ReconciliationReceipt.organization_id == org_id,
                ReconciliationReceipt.calculation_id == calculation_id,
            )
            .order_by(
                ReconciliationReceipt.receipt_date,
                ReconciliationReceipt.receipt_number,
                ReconciliationReceipt.id,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_for_calculations(
        self, org_id: uuid.UUID, calculation_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> list[ReconciliationReceipt]:
        ordered = sorted(set(calculation_ids))
        if not ordered:
            return []
        stmt = (
            select(ReconciliationReceipt)
            .where(
                ReconciliationReceipt.organization_id == org_id,
                ReconciliationReceipt.calculation_id.in_(ordered),
            )
            .order_by(
                ReconciliationReceipt.calculation_id,
                ReconciliationReceipt.receipt_date,
                ReconciliationReceipt.receipt_number,
                ReconciliationReceipt.id,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ReconciliationReceipt) -> None:
        self._session.add(row)


class ReconciliationAdjustmentRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_calculation(
        self, org_id: uuid.UUID, calculation_id: uuid.UUID
    ) -> list[ReconciliationAdjustment]:
        stmt = (
            select(ReconciliationAdjustment)
            .where(
                ReconciliationAdjustment.organization_id == org_id,
                ReconciliationAdjustment.calculation_id == calculation_id,
            )
            .order_by(
                ReconciliationAdjustment.calculation_line_id,
                ReconciliationAdjustment.receipt_id,
                ReconciliationAdjustment.sequence_no,
                ReconciliationAdjustment.rule_key,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ReconciliationAdjustment) -> None:
        self._session.add(row)


class ReconciliationDiscrepancyRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(
        self, discrepancy_id: uuid.UUID, org_id: uuid.UUID
    ) -> ReconciliationDiscrepancy | None:
        stmt = select(ReconciliationDiscrepancy).where(
            ReconciliationDiscrepancy.id == discrepancy_id,
            ReconciliationDiscrepancy.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self, discrepancy_id: uuid.UUID, org_id: uuid.UUID
    ) -> ReconciliationDiscrepancy | None:
        stmt = (
            select(ReconciliationDiscrepancy)
            .where(
                ReconciliationDiscrepancy.id == discrepancy_id,
                ReconciliationDiscrepancy.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: ReconciliationDiscrepancy) -> None:
        self._session.add(row)

    def open_blocking_count(self, org_id: uuid.UUID, calculation_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ReconciliationDiscrepancy)
            .where(
                ReconciliationDiscrepancy.organization_id == org_id,
                ReconciliationDiscrepancy.calculation_id == calculation_id,
                ReconciliationDiscrepancy.severity == "blocking",
                ReconciliationDiscrepancy.status == "open",
            )
        )
        return int(self._session.execute(stmt).scalar_one())

    def list_for_calculation(
        self,
        org_id: uuid.UUID,
        calculation_id: uuid.UUID,
        *,
        status: str | None = None,
        severity: str | None = None,
        limit: int | None = 100,
        offset: int = 0,
    ) -> list[ReconciliationDiscrepancy]:
        stmt = select(ReconciliationDiscrepancy).where(
            ReconciliationDiscrepancy.organization_id == org_id,
            ReconciliationDiscrepancy.calculation_id == calculation_id,
        )
        if status is not None:
            stmt = stmt.where(ReconciliationDiscrepancy.status == status)
        if severity is not None:
            stmt = stmt.where(ReconciliationDiscrepancy.severity == severity)
        stmt = stmt.order_by(
            ReconciliationDiscrepancy.created_at,
            ReconciliationDiscrepancy.discrepancy_key,
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        if offset:
            stmt = stmt.offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def list_for_calculations(
        self, org_id: uuid.UUID, calculation_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> list[ReconciliationDiscrepancy]:
        ordered = sorted(set(calculation_ids))
        if not ordered:
            return []
        stmt = (
            select(ReconciliationDiscrepancy)
            .where(
                ReconciliationDiscrepancy.organization_id == org_id,
                ReconciliationDiscrepancy.calculation_id.in_(ordered),
            )
            .order_by(
                ReconciliationDiscrepancy.calculation_id,
                ReconciliationDiscrepancy.created_at,
                ReconciliationDiscrepancy.discrepancy_key,
            )
        )
        return list(self._session.execute(stmt).scalars().all())


class SettlementPreparationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(
        self, preparation_id: uuid.UUID, org_id: uuid.UUID
    ) -> SettlementPreparation | None:
        stmt = select(SettlementPreparation).where(
            SettlementPreparation.id == preparation_id,
            SettlementPreparation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self, preparation_id: uuid.UUID, org_id: uuid.UUID
    ) -> SettlementPreparation | None:
        stmt = (
            select(SettlementPreparation)
            .where(
                SettlementPreparation.id == preparation_id,
                SettlementPreparation.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: SettlementPreparation) -> None:
        self._session.add(row)

    def active_for_reconciliation(
        self, org_id: uuid.UUID, reconciliation_id: uuid.UUID
    ) -> SettlementPreparation | None:
        stmt = select(SettlementPreparation).where(
            SettlementPreparation.organization_id == org_id,
            SettlementPreparation.reconciliation_id == reconciliation_id,
            SettlementPreparation.status == SETTLEMENT_STATUS_PREPARED,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_scope(
        self,
        org_id: uuid.UUID,
        *,
        scope_type: str,
        contract_id: uuid.UUID | None,
        purchase_order_id: uuid.UUID | None,
    ) -> list[SettlementPreparation]:
        stmt = (
            select(SettlementPreparation)
            .join(
                Reconciliation,
                (Reconciliation.id == SettlementPreparation.reconciliation_id)
                & (Reconciliation.organization_id == SettlementPreparation.organization_id),
            )
            .where(
                SettlementPreparation.organization_id == org_id,
                SettlementPreparation.status == SETTLEMENT_STATUS_PREPARED,
                Reconciliation.scope_type == scope_type,
            )
        )
        if scope_type == "purchase_order":
            stmt = stmt.where(Reconciliation.purchase_order_id == purchase_order_id)
        else:
            stmt = stmt.where(Reconciliation.contract_id == contract_id)
        stmt = stmt.order_by(SettlementPreparation.created_at, SettlementPreparation.id)
        return list(self._session.execute(stmt).scalars().all())

    def list_active_for_reconciliations(
        self, org_id: uuid.UUID, reconciliation_ids: list[uuid.UUID]
    ) -> list[SettlementPreparation]:
        ordered = sorted(set(reconciliation_ids))
        if not ordered:
            return []
        stmt = (
            select(SettlementPreparation)
            .where(
                SettlementPreparation.organization_id == org_id,
                SettlementPreparation.reconciliation_id.in_(ordered),
                SettlementPreparation.status == SETTLEMENT_STATUS_PREPARED,
            )
            .order_by(SettlementPreparation.created_at, SettlementPreparation.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
        reconciliation_id: uuid.UUID | None = None,
        supplier_party_id: uuid.UUID | None = None,
        contract_id: uuid.UUID | None = None,
        purchase_order_id: uuid.UUID | None = None,
        currency: str | None = None,
        status: str | None = None,
        statuses: tuple[str, ...] | None = None,
        preparation_number: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int | None = 50,
        offset: int = 0,
    ) -> list[SettlementPreparation]:
        stmt: Select[Any] = select(SettlementPreparation).where(
            SettlementPreparation.organization_id == org_id
        )
        if branch_id is not None:
            stmt = stmt.where(SettlementPreparation.branch_id == branch_id)
        if reconciliation_id is not None:
            stmt = stmt.where(SettlementPreparation.reconciliation_id == reconciliation_id)
        if supplier_party_id is not None:
            stmt = stmt.where(SettlementPreparation.supplier_party_id == supplier_party_id)
        if contract_id is not None:
            stmt = stmt.where(SettlementPreparation.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(SettlementPreparation.purchase_order_id == purchase_order_id)
        if currency is not None:
            stmt = stmt.where(SettlementPreparation.currency == currency)
        if status is not None:
            stmt = stmt.where(SettlementPreparation.status == status)
        if statuses is not None:
            stmt = stmt.where(SettlementPreparation.status.in_(statuses))
        if preparation_number is not None:
            stmt = stmt.where(SettlementPreparation.preparation_number == preparation_number)
        if date_from is not None:
            start = datetime.combine(date_from, time.min, tzinfo=UTC)
            stmt = stmt.where(SettlementPreparation.prepared_at >= start)
        if date_to is not None:
            end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
            stmt = stmt.where(SettlementPreparation.prepared_at < end)
        stmt = stmt.order_by(
            SettlementPreparation.prepared_at.desc(),
            SettlementPreparation.id.desc(),
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        if offset:
            stmt = stmt.offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def prepared_sum_by_reconciliations(
        self, org_id: uuid.UUID, reconciliation_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, Decimal]:
        ordered = sorted(set(reconciliation_ids))
        if not ordered:
            return {}
        rows = self.list_active_for_reconciliations(org_id, ordered)
        out: dict[uuid.UUID, Decimal] = {}
        for row in rows:
            out[row.reconciliation_id] = out.get(row.reconciliation_id, Decimal("0")) + Decimal(
                row.proposed_payable_amount
            )
        return out
