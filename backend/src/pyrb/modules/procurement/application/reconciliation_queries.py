"""P3.5 reconciliation and settlement read services. Read-only, org-scoped."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationDeniedError
from pyrb.modules.mdm import get_party
from pyrb.modules.procurement.application.dto import (
    ContractReconciliationDiscrepancySummaryView,
    ContractReconciliationItemView,
    ContractReconciliationLineSummaryView,
    ContractReconciliationSummaryView,
    ReconciliationAdjustmentView,
    ReconciliationBreakdownView,
    ReconciliationCalculationView,
    ReconciliationDiscrepancyView,
    ReconciliationLineDiscrepancySummaryView,
    ReconciliationLineView,
    ReconciliationReceiptView,
    ReconciliationView,
    SettlementPreparationView,
    SupplierContractSummaryView,
    SupplierPurchaseOrderSummaryView,
    SupplierReconciliationCurrencySummaryView,
    SupplierReconciliationItemView,
    SupplierReconciliationSummaryView,
    SupplierSettlementPreparationItemView,
)
from pyrb.modules.procurement.domain.errors import (
    ContractNotFoundError,
    ProcurementInvalidError,
    ReconciliationNotCalculatedError,
    ReconciliationNotFoundError,
    ReconciliationSupplierNotFoundError,
    SettlementPreparationNotFoundError,
)
from pyrb.modules.procurement.domain.receipt_rules import allowed_commitment_kg
from pyrb.modules.procurement.domain.reconciliation_rules import (
    DISCREPANCY_STATUSES,
    RECONCILIATION_STATUS_APPROVED,
    RECONCILIATION_STATUS_CALCULATED,
    RECONCILIATION_STATUS_DRAFT,
    RECONCILIATION_STATUS_SUPERSEDED,
    RECONCILIATION_STATUSES,
    SCOPES,
    SETTLEMENT_STATUSES,
    SEVERITY_LEVELS,
)
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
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
from pyrb.modules.procurement.infrastructure.reconciliation_repositories import (
    ReconciliationAdjustmentRepository,
    ReconciliationCalculationRepository,
    ReconciliationDiscrepancyRepository,
    ReconciliationLineRepository,
    ReconciliationReceiptRepository,
    ReconciliationRepository,
    SettlementPreparationRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
)

_ACTUAL_PAYMENTS_STATUS = "not_implemented"


def reconciliation_view(row: Reconciliation) -> ReconciliationView:
    return ReconciliationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        reconciliation_number=row.reconciliation_number,
        scope_type=row.scope_type,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        currency=row.currency,
        status=row.status,
        reconciliation_date=row.reconciliation_date,
        notes=row.notes,
        version=row.version,
        approved_calculation_id=row.approved_calculation_id,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        superseded_at=row.superseded_at,
        superseded_by_id=row.superseded_by_id,
        supersede_reason=row.supersede_reason,
        superseded_by_reconciliation_id=row.superseded_by_reconciliation_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def calculation_view(row: ReconciliationCalculation) -> ReconciliationCalculationView:
    return ReconciliationCalculationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        reconciliation_id=row.reconciliation_id,
        version_no=row.version_no,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        currency=row.currency,
        source_fingerprint=row.source_fingerprint,
        gross_commercial_amount=Decimal(row.gross_commercial_amount),
        approved_adjustment_amount=Decimal(row.approved_adjustment_amount),
        proposed_payable_amount=Decimal(row.proposed_payable_amount),
        source_snapshot=dict(row.source_snapshot),
        calculated_at=row.calculated_at,
        calculated_by_id=row.calculated_by_id,
    )


_EMPTY_LINE_DISCREPANCY_SUMMARY = ReconciliationLineDiscrepancySummaryView(
    total_count=0,
    open_count=0,
    resolved_count=0,
    superseded_count=0,
    open_blocking_count=0,
    open_warning_count=0,
    open_info_count=0,
    discrepancy_ids=(),
)


def _line_discrepancy_summary(
    rows: list[ReconciliationDiscrepancy],
) -> ReconciliationLineDiscrepancySummaryView:
    open_rows = [row for row in rows if row.status == "open"]
    return ReconciliationLineDiscrepancySummaryView(
        total_count=len(rows),
        open_count=len(open_rows),
        resolved_count=sum(1 for row in rows if row.status == "resolved"),
        superseded_count=sum(1 for row in rows if row.status == "superseded"),
        open_blocking_count=sum(1 for row in open_rows if row.severity == "blocking"),
        open_warning_count=sum(1 for row in open_rows if row.severity == "warning"),
        open_info_count=sum(1 for row in open_rows if row.severity == "info"),
        discrepancy_ids=tuple(sorted(row.id for row in rows)),
    )


def line_view(
    row: ReconciliationLine,
    *,
    discrepancy_summary: ReconciliationLineDiscrepancySummaryView | None = None,
) -> ReconciliationLineView:
    return ReconciliationLineView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        calculation_id=row.calculation_id,
        line_sequence=row.line_sequence,
        line_type=row.line_type,
        line_number=row.line_number,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contract_line_id=row.contract_line_id,
        purchase_order_line_id=row.purchase_order_line_id,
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
        currency=row.currency,
        contracted_quantity_kg=Decimal(row.contracted_quantity_kg),
        allowed_quantity_kg=Decimal(row.allowed_quantity_kg),
        weighed_quantity_kg=Decimal(row.weighed_quantity_kg),
        inspected_quantity_kg=Decimal(row.inspected_quantity_kg),
        accepted_physical_quantity_kg=Decimal(row.accepted_physical_quantity_kg),
        posted_inventory_quantity_kg=Decimal(row.posted_inventory_quantity_kg),
        commercial_payable_quantity_kg=Decimal(row.commercial_payable_quantity_kg),
        quality_deduction_quantity_kg=Decimal(row.quality_deduction_quantity_kg),
        remaining_contractual_quantity_kg=Decimal(row.remaining_contractual_quantity_kg),
        outstanding_quantity_kg=Decimal(row.outstanding_quantity_kg),
        over_received_quantity_kg=Decimal(row.over_received_quantity_kg),
        reversed_quantity_kg=Decimal(row.reversed_quantity_kg),
        gross_commercial_amount=Decimal(row.gross_commercial_amount),
        approved_adjustment_amount=Decimal(row.approved_adjustment_amount),
        proposed_payable_amount=Decimal(row.proposed_payable_amount),
        pricing_snapshot=dict(row.pricing_snapshot),
        adjustment_snapshot=list(row.adjustment_snapshot),
        discrepancy_summary=(
            _EMPTY_LINE_DISCREPANCY_SUMMARY if discrepancy_summary is None else discrepancy_summary
        ),
    )


def receipt_view(row: ReconciliationReceipt) -> ReconciliationReceiptView:
    return ReconciliationReceiptView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        calculation_id=row.calculation_id,
        receipt_id=row.receipt_id,
        receipt_number=row.receipt_number,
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
        weighed_quantity_kg=Decimal(row.weighed_quantity_kg),
        accepted_physical_quantity_kg=Decimal(row.accepted_physical_quantity_kg),
        posted_inventory_quantity_kg=Decimal(row.posted_inventory_quantity_kg),
        commercial_payable_quantity_kg=Decimal(row.commercial_payable_quantity_kg),
        quality_deduction_quantity_kg=Decimal(row.quality_deduction_quantity_kg),
        source_evidence_valid=row.source_evidence_valid,
        source_snapshot=dict(row.source_snapshot),
    )


def adjustment_view(row: ReconciliationAdjustment) -> ReconciliationAdjustmentView:
    return ReconciliationAdjustmentView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        calculation_id=row.calculation_id,
        calculation_line_id=row.calculation_line_id,
        receipt_id=row.receipt_id,
        evaluation_id=row.evaluation_id,
        sequence_no=row.sequence_no,
        rule_key=row.rule_key,
        policy_id=row.policy_id,
        policy_code=row.policy_code,
        policy_version=row.policy_version,
        policy_type=row.policy_type,
        parameter_id=row.parameter_id,
        calculation_basis=row.calculation_basis,
        basis_quantity=Decimal(row.basis_quantity),
        deduction_quantity=Decimal(row.deduction_quantity),
        explanation=row.explanation,
        affects=row.affects,
    )


def discrepancy_view(row: ReconciliationDiscrepancy) -> ReconciliationDiscrepancyView:
    return ReconciliationDiscrepancyView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        reconciliation_id=row.reconciliation_id,
        calculation_id=row.calculation_id,
        calculation_line_id=row.calculation_line_id,
        source_receipt_id=row.source_receipt_id,
        discrepancy_key=row.discrepancy_key,
        discrepancy_type=row.discrepancy_type,
        severity=row.severity,
        description=row.description,
        expected_value=row.expected_value,
        actual_value=row.actual_value,
        difference=row.difference,
        value_unit=row.value_unit,
        value_kind=row.value_kind,
        status=row.status,
        resolution_reason=row.resolution_reason,
        resolution_evidence_reference=row.resolution_evidence_reference,
        resolved_at=row.resolved_at,
        resolved_by_id=row.resolved_by_id,
        superseded_at=row.superseded_at,
        superseded_by_calculation_id=row.superseded_by_calculation_id,
        version=row.version,
        created_at=row.created_at,
    )


def settlement_view(row: SettlementPreparation) -> SettlementPreparationView:
    return SettlementPreparationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        preparation_number=row.preparation_number,
        reconciliation_id=row.reconciliation_id,
        calculation_id=row.calculation_id,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        currency=row.currency,
        status=row.status,
        gross_commercial_amount=Decimal(row.gross_commercial_amount),
        approved_adjustment_amount=Decimal(row.approved_adjustment_amount),
        proposed_payable_amount=Decimal(row.proposed_payable_amount),
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        supporting_snapshot=dict(row.supporting_snapshot),
        notes=row.notes,
        prepared_at=row.prepared_at,
        prepared_by_id=row.prepared_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def get_reconciliation(
    session: SASession, reconciliation_id: uuid.UUID, org_id: uuid.UUID
) -> ReconciliationView:
    row = ReconciliationRepository(session).get_in_org(reconciliation_id, org_id)
    if row is None:
        raise ReconciliationNotFoundError()
    return reconciliation_view(row)


def list_reconciliations(
    session: SASession,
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
    limit: int = 50,
    offset: int = 0,
) -> list[ReconciliationView]:
    if scope_type is not None and scope_type not in SCOPES:
        raise ProcurementInvalidError("Unknown reconciliation scope_type filter.")
    if status is not None and status not in RECONCILIATION_STATUSES:
        raise ProcurementInvalidError("Unknown reconciliation status filter.")
    if statuses is not None and set(statuses) - RECONCILIATION_STATUSES:
        raise ProcurementInvalidError("Unknown reconciliation status filter.")
    rows = ReconciliationRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        scope_type=scope_type,
        status=status,
        statuses=statuses,
        reconciliation_number=reconciliation_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [reconciliation_view(row) for row in rows]


def _select_calculation(
    session: SASession,
    reconciliation: Reconciliation,
    calculation_id: uuid.UUID | None,
) -> ReconciliationCalculation:
    repo = ReconciliationCalculationRepository(session)
    if calculation_id is not None:
        row = repo.get_in_org(calculation_id, reconciliation.organization_id)
        if row is None or row.reconciliation_id != reconciliation.id:
            raise ReconciliationNotCalculatedError()
        return row
    if (
        reconciliation.status
        in (
            RECONCILIATION_STATUS_APPROVED,
            RECONCILIATION_STATUS_SUPERSEDED,
        )
        and reconciliation.approved_calculation_id is not None
    ):
        row = repo.get_in_org(
            reconciliation.approved_calculation_id, reconciliation.organization_id
        )
        if row is not None and row.reconciliation_id == reconciliation.id:
            return row
    latest = repo.latest_for_reconciliation(reconciliation.organization_id, reconciliation.id)
    if latest is None:
        raise ReconciliationNotCalculatedError()
    return latest


def get_reconciliation_breakdown(
    session: SASession,
    reconciliation_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    calculation_id: uuid.UUID | None = None,
    require_approved: bool = False,
) -> ReconciliationBreakdownView:
    reconciliation = ReconciliationRepository(session).get_in_org(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    if require_approved and (
        reconciliation.status
        not in (RECONCILIATION_STATUS_APPROVED, RECONCILIATION_STATUS_SUPERSEDED)
        or reconciliation.approved_calculation_id is None
        or (calculation_id is not None and calculation_id != reconciliation.approved_calculation_id)
    ):
        raise AuthorizationDeniedError()
    calculation = _select_calculation(session, reconciliation, calculation_id)
    lines = ReconciliationLineRepository(session).list_for_calculation(org_id, calculation.id)
    receipts = ReconciliationReceiptRepository(session).list_for_calculation(org_id, calculation.id)
    adjustments = ReconciliationAdjustmentRepository(session).list_for_calculation(
        org_id, calculation.id
    )
    discrepancies = ReconciliationDiscrepancyRepository(session).list_for_calculation(
        org_id, calculation.id, limit=None, offset=0
    )
    discrepancies_by_line: dict[uuid.UUID, list[ReconciliationDiscrepancy]] = defaultdict(list)
    for discrepancy in discrepancies:
        if discrepancy.calculation_line_id is not None:
            discrepancies_by_line[discrepancy.calculation_line_id].append(discrepancy)
    preparations = SettlementPreparationRepository(session).list_in_org(
        org_id,
        reconciliation_id=reconciliation.id,
        limit=None,
        offset=0,
    )
    return ReconciliationBreakdownView(
        reconciliation=reconciliation_view(reconciliation),
        calculation=calculation_view(calculation),
        lines=tuple(
            line_view(
                row,
                discrepancy_summary=_line_discrepancy_summary(
                    discrepancies_by_line.get(row.id, [])
                ),
            )
            for row in lines
        ),
        receipts=tuple(receipt_view(row) for row in receipts),
        adjustments=tuple(adjustment_view(row) for row in adjustments),
        discrepancies=tuple(discrepancy_view(row) for row in discrepancies),
        settlement_preparations=tuple(settlement_view(row) for row in preparations),
    )


def list_reconciliation_calculations(
    session: SASession,
    reconciliation_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[ReconciliationCalculationView]:
    reconciliation = ReconciliationRepository(session).get_in_org(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    rows = ReconciliationCalculationRepository(session).list_for_reconciliation(
        org_id, reconciliation.id, limit=limit, offset=offset
    )
    return [calculation_view(row) for row in rows]


def list_reconciliation_discrepancies(
    session: SASession,
    reconciliation_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    calculation_id: uuid.UUID | None = None,
    status: str | None = None,
    severity: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ReconciliationDiscrepancyView]:
    if status is not None and status not in DISCREPANCY_STATUSES:
        raise ProcurementInvalidError("Unknown discrepancy status filter.")
    if severity is not None and severity not in SEVERITY_LEVELS:
        raise ProcurementInvalidError("Unknown discrepancy severity filter.")
    reconciliation = ReconciliationRepository(session).get_in_org(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    calculation = _select_calculation(session, reconciliation, calculation_id)
    rows = ReconciliationDiscrepancyRepository(session).list_for_calculation(
        org_id,
        calculation.id,
        status=status,
        severity=severity,
        limit=limit,
        offset=offset,
    )
    return [discrepancy_view(row) for row in rows]


def get_settlement_preparation(
    session: SASession, preparation_id: uuid.UUID, org_id: uuid.UUID
) -> SettlementPreparationView:
    row = SettlementPreparationRepository(session).get_in_org(preparation_id, org_id)
    if row is None:
        raise SettlementPreparationNotFoundError()
    return settlement_view(row)


def list_settlement_preparations(
    session: SASession,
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
    limit: int = 50,
    offset: int = 0,
) -> list[SettlementPreparationView]:
    if status is not None and status not in SETTLEMENT_STATUSES:
        raise ProcurementInvalidError("Unknown settlement preparation status filter.")
    if statuses is not None and set(statuses) - SETTLEMENT_STATUSES:
        raise ProcurementInvalidError("Unknown settlement preparation status filter.")
    rows = SettlementPreparationRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        reconciliation_id=reconciliation_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        currency=currency,
        status=status,
        statuses=statuses,
        preparation_number=preparation_number,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [settlement_view(row) for row in rows]


@dataclass
class _ContractCurrencyBucket:
    draft_count: int = 0
    draft_amount: Decimal = Decimal("0.00")
    approved_count: int = 0
    approved_amount: Decimal = Decimal("0.00")


@dataclass
class _ContractLineBucket:
    contract_line_id: uuid.UUID | None
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    currency: str
    contracted_quantity: Decimal
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    contracted_quantity_kg: Decimal
    allowed_quantity_kg: Decimal
    weighed_quantity_kg: Decimal = Decimal("0")
    inspected_quantity_kg: Decimal = Decimal("0")
    accepted_physical_quantity_kg: Decimal = Decimal("0")
    posted_inventory_quantity_kg: Decimal = Decimal("0")
    commercial_payable_quantity_kg: Decimal = Decimal("0")
    quality_deduction_quantity_kg: Decimal = Decimal("0")
    reversed_quantity_kg: Decimal = Decimal("0")
    gross_commercial_amount: Decimal = Decimal("0.00")
    approved_adjustment_amount: Decimal = Decimal("0.00")
    proposed_payable_amount: Decimal = Decimal("0.00")
    purchase_order_line_ids: set[uuid.UUID] = field(default_factory=set)
    reconciliation_ids: set[uuid.UUID] = field(default_factory=set)
    open_blocking_discrepancy_count: int = 0
    open_warning_discrepancy_count: int = 0


def get_contract_reconciliation_summary(
    session: SASession,
    contract_id: uuid.UUID,
    org_id: uuid.UUID,
) -> ContractReconciliationSummaryView:
    contract = ContractRepository(session).get_in_org(contract_id, org_id)
    if contract is None:
        raise ContractNotFoundError()
    reconciliations = ReconciliationRepository(session).list_in_org(
        org_id,
        contract_id=contract.id,
        statuses=(
            RECONCILIATION_STATUS_DRAFT,
            RECONCILIATION_STATUS_CALCULATED,
            RECONCILIATION_STATUS_APPROVED,
        ),
        limit=None,
        offset=0,
    )
    reconciliations.sort(key=lambda row: (row.reconciliation_number, str(row.id)))
    calc_repo = ReconciliationCalculationRepository(session)
    line_repo = ReconciliationLineRepository(session)
    discrepancy_repo = ReconciliationDiscrepancyRepository(session)
    settlement_repo = SettlementPreparationRepository(session)
    active_preparations = settlement_repo.list_in_org(
        org_id,
        contract_id=contract.id,
        statuses=("prepared",),
        limit=None,
        offset=0,
    )
    preparations_by_reconciliation: dict[uuid.UUID, list[SettlementPreparation]] = defaultdict(list)
    for preparation in active_preparations:
        preparations_by_reconciliation[preparation.reconciliation_id].append(preparation)

    contract_lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
    contract_line_ids = {line.id for line in contract_lines}
    buckets: dict[tuple[str, uuid.UUID], _ContractLineBucket] = {}
    ordered_keys: list[tuple[str, uuid.UUID]] = []
    for line in contract_lines:
        key = ("contract_line", line.id)
        ordered_keys.append(key)
        contracted_kg = Decimal(line.contracted_quantity) * Decimal(line.unit_factor_snapshot)
        buckets[key] = _ContractLineBucket(
            contract_line_id=line.id,
            product_id=line.product_id,
            product_variant_id=line.product_variant_id,
            currency=contract.currency,
            contracted_quantity=Decimal(line.contracted_quantity),
            unit_code_snapshot=line.unit_code_snapshot,
            unit_factor_snapshot=Decimal(line.unit_factor_snapshot),
            contracted_quantity_kg=contracted_kg,
            allowed_quantity_kg=allowed_commitment_kg(
                Decimal(line.contracted_quantity),
                Decimal(line.unit_factor_snapshot),
                tolerance_percent=line.quantity_tolerance_percent,
            ),
        )

    receipt_repo = PurchaseReceiptRepository(session)
    for receipt in receipt_repo.list_for_contract_deliveries(
        org_id, contract.id, statuses=("posted", "reversed")
    ):
        if receipt.contract_line_id in contract_line_ids:
            key = ("contract_line", receipt.contract_line_id)
        elif receipt.purchase_order_line_id is not None:
            key = ("purchase_order_line", receipt.purchase_order_line_id)
        else:
            key = ("contract_receipt", receipt.id)
        if key not in buckets:
            buckets[key] = _ContractLineBucket(
                contract_line_id=None,
                product_id=receipt.product_id,
                product_variant_id=receipt.product_variant_id,
                currency=contract.currency,
                contracted_quantity=Decimal("0"),
                unit_code_snapshot=receipt.unit_code,
                unit_factor_snapshot=Decimal("1"),
                contracted_quantity_kg=Decimal("0"),
                allowed_quantity_kg=Decimal("0"),
            )
            ordered_keys.append(key)
        bucket = buckets[key]
        if receipt.purchase_order_line_id is not None:
            bucket.purchase_order_line_ids.add(receipt.purchase_order_line_id)
        physical = Decimal(receipt.physical_quantity)
        if receipt.status == "reversed":
            bucket.reversed_quantity_kg += physical
            continue
        adjusted = Decimal(receipt.quality_adjusted_quantity)
        inventory = Decimal(receipt.inventory_quantity)
        bucket.weighed_quantity_kg += physical
        bucket.inspected_quantity_kg += physical
        bucket.accepted_physical_quantity_kg += physical
        bucket.posted_inventory_quantity_kg += inventory
        bucket.commercial_payable_quantity_kg += adjusted
        bucket.quality_deduction_quantity_kg += physical - adjusted

    currency_buckets: dict[str, _ContractCurrencyBucket] = {}
    reconciliation_items: list[ContractReconciliationItemView] = []
    discrepancy_counts = {
        "total": 0,
        "open": 0,
        "resolved": 0,
        "superseded": 0,
        "open_blocking": 0,
        "open_warning": 0,
        "open_info": 0,
    }
    prepared_count = 0
    prepared_amount = Decimal("0.00")
    preparation_ids: set[uuid.UUID] = set()
    for preparation in active_preparations:
        prepared_count += 1
        prepared_amount += Decimal(preparation.proposed_payable_amount)
        preparation_ids.add(preparation.id)

    for reconciliation in reconciliations:
        calc = None
        if (
            reconciliation.status == RECONCILIATION_STATUS_APPROVED
            and reconciliation.approved_calculation_id is not None
        ):
            calc = calc_repo.get_in_org(
                reconciliation.approved_calculation_id, reconciliation.organization_id
            )
        if calc is None:
            calc = calc_repo.latest_for_reconciliation(
                reconciliation.organization_id, reconciliation.id
            )
        calc_lines = [] if calc is None else line_repo.list_for_calculation(org_id, calc.id)
        calc_discrepancies = (
            []
            if calc is None
            else discrepancy_repo.list_for_calculation(org_id, calc.id, limit=None, offset=0)
        )
        discrepancies_by_line: dict[uuid.UUID, list[ReconciliationDiscrepancy]] = defaultdict(list)
        for item in calc_discrepancies:
            discrepancy_counts["total"] += 1
            discrepancy_counts[item.status] = int(discrepancy_counts[item.status]) + 1
            if item.status == "open":
                discrepancy_counts[f"open_{item.severity}"] = (
                    int(discrepancy_counts[f"open_{item.severity}"]) + 1
                )
            if item.calculation_line_id is not None:
                discrepancies_by_line[item.calculation_line_id].append(item)
        gross = sum(
            (Decimal(line.gross_commercial_amount) for line in calc_lines),
            Decimal("0.00"),
        )
        adjustment = sum(
            (Decimal(line.approved_adjustment_amount) for line in calc_lines),
            Decimal("0.00"),
        )
        payable = sum(
            (Decimal(line.proposed_payable_amount) for line in calc_lines),
            Decimal("0.00"),
        )
        accepted = sum(
            (Decimal(line.accepted_physical_quantity_kg) for line in calc_lines),
            Decimal("0"),
        )
        inventory = sum(
            (Decimal(line.posted_inventory_quantity_kg) for line in calc_lines),
            Decimal("0"),
        )
        commercial = sum(
            (Decimal(line.commercial_payable_quantity_kg) for line in calc_lines),
            Decimal("0"),
        )
        for calc_line in calc_lines:
            if calc_line.contract_line_id in contract_line_ids:
                key = ("contract_line", calc_line.contract_line_id)
            elif calc_line.purchase_order_line_id is not None:
                key = ("purchase_order_line", calc_line.purchase_order_line_id)
            else:
                key = ("snapshot_line", calc_line.id)
            if key not in buckets:
                buckets[key] = _ContractLineBucket(
                    contract_line_id=None,
                    product_id=calc_line.product_id,
                    product_variant_id=calc_line.product_variant_id,
                    currency=calc_line.currency,
                    contracted_quantity=Decimal(calc_line.contracted_quantity),
                    unit_code_snapshot=calc_line.unit_code_snapshot,
                    unit_factor_snapshot=Decimal(calc_line.unit_factor_snapshot),
                    contracted_quantity_kg=Decimal(calc_line.contracted_quantity_kg),
                    allowed_quantity_kg=Decimal(calc_line.allowed_quantity_kg),
                )
                ordered_keys.append(key)
            bucket = buckets[key]
            bucket.gross_commercial_amount += Decimal(calc_line.gross_commercial_amount)
            bucket.approved_adjustment_amount += Decimal(calc_line.approved_adjustment_amount)
            bucket.proposed_payable_amount += Decimal(calc_line.proposed_payable_amount)
            bucket.reconciliation_ids.add(reconciliation.id)
            if calc_line.purchase_order_line_id is not None:
                bucket.purchase_order_line_ids.add(calc_line.purchase_order_line_id)
            for discrepancy in discrepancies_by_line.get(calc_line.id, []):
                if discrepancy.status == "open":
                    if discrepancy.severity == "blocking":
                        bucket.open_blocking_discrepancy_count += 1
                    elif discrepancy.severity == "warning":
                        bucket.open_warning_discrepancy_count += 1
        currency_bucket = currency_buckets.setdefault(
            reconciliation.currency, _ContractCurrencyBucket()
        )
        if reconciliation.status == RECONCILIATION_STATUS_APPROVED:
            currency_bucket.approved_count += 1
            currency_bucket.approved_amount += payable
        else:
            currency_bucket.draft_count += 1
            currency_bucket.draft_amount += payable
        open_blocking = sum(
            1
            for item in calc_discrepancies
            if item.status == "open" and item.severity == "blocking"
        )
        open_warning = sum(
            1 for item in calc_discrepancies if item.status == "open" and item.severity == "warning"
        )
        prep_ids = tuple(
            sorted(prep.id for prep in preparations_by_reconciliation.get(reconciliation.id, []))
        )
        reconciliation_items.append(
            ContractReconciliationItemView(
                reconciliation_id=reconciliation.id,
                reconciliation_number=reconciliation.reconciliation_number,
                status=reconciliation.status,
                scope_type=reconciliation.scope_type,
                purchase_order_id=reconciliation.purchase_order_id,
                calculation_id=None if calc is None else calc.id,
                calculation_version=None if calc is None else calc.version_no,
                currency=reconciliation.currency,
                gross_commercial_amount=gross,
                approved_adjustment_amount=adjustment,
                proposed_payable_amount=payable,
                accepted_physical_quantity_kg=accepted,
                posted_inventory_quantity_kg=inventory,
                commercial_payable_quantity_kg=commercial,
                open_blocking_discrepancy_count=open_blocking,
                open_warning_discrepancy_count=open_warning,
                approved_at=reconciliation.approved_at,
                settlement_preparation_ids=prep_ids,
            )
        )

    line_views: list[ContractReconciliationLineSummaryView] = []
    for key in ordered_keys:
        bucket = buckets[key]
        received = bucket.posted_inventory_quantity_kg
        remaining = bucket.allowed_quantity_kg - received
        if remaining < 0:
            remaining = Decimal("0")
        outstanding = bucket.contracted_quantity_kg - received
        if outstanding < 0:
            outstanding = Decimal("0")
        over_received = received - bucket.contracted_quantity_kg
        if over_received < 0:
            over_received = Decimal("0")
        line_views.append(
            ContractReconciliationLineSummaryView(
                contract_line_id=bucket.contract_line_id,
                purchase_order_line_ids=tuple(sorted(bucket.purchase_order_line_ids)),
                product_id=bucket.product_id,
                product_variant_id=bucket.product_variant_id,
                currency=bucket.currency,
                contracted_quantity=bucket.contracted_quantity,
                unit_code_snapshot=bucket.unit_code_snapshot,
                unit_factor_snapshot=bucket.unit_factor_snapshot,
                contracted_quantity_kg=bucket.contracted_quantity_kg,
                allowed_quantity_kg=bucket.allowed_quantity_kg,
                weighed_quantity_kg=bucket.weighed_quantity_kg,
                inspected_quantity_kg=bucket.inspected_quantity_kg,
                accepted_physical_quantity_kg=bucket.accepted_physical_quantity_kg,
                posted_inventory_quantity_kg=bucket.posted_inventory_quantity_kg,
                commercial_payable_quantity_kg=bucket.commercial_payable_quantity_kg,
                quality_deduction_quantity_kg=bucket.quality_deduction_quantity_kg,
                remaining_contractual_quantity_kg=remaining,
                outstanding_quantity_kg=outstanding,
                over_received_quantity_kg=over_received,
                reversed_quantity_kg=bucket.reversed_quantity_kg,
                gross_commercial_amount=bucket.gross_commercial_amount,
                approved_adjustment_amount=bucket.approved_adjustment_amount,
                proposed_payable_amount=bucket.proposed_payable_amount,
                reconciliation_ids=tuple(sorted(bucket.reconciliation_ids)),
                open_blocking_discrepancy_count=bucket.open_blocking_discrepancy_count,
                open_warning_discrepancy_count=bucket.open_warning_discrepancy_count,
            )
        )
    currency_values = currency_buckets.get(contract.currency)
    if currency_values is None:
        draft_count = 0
        draft_amount = Decimal("0.00")
        approved_count = 0
        approved_amount = Decimal("0.00")
    else:
        draft_count = currency_values.draft_count
        draft_amount = currency_values.draft_amount
        approved_count = currency_values.approved_count
        approved_amount = currency_values.approved_amount
    return ContractReconciliationSummaryView(
        contract_id=contract.id,
        contract_number=contract.contract_number,
        branch_id=contract.branch_id,
        supplier_party_id=contract.supplier_party_id,
        currency=contract.currency,
        status=contract.status,
        draft_reconciliation_count=draft_count,
        draft_reconciliation_amount=draft_amount,
        approved_reconciliation_count=approved_count,
        approved_reconciliation_amount=approved_amount,
        prepared_settlement_count=prepared_count,
        prepared_settlement_amount=prepared_amount,
        actual_payments_amount=None,
        actual_payments_status=_ACTUAL_PAYMENTS_STATUS,
        lines=tuple(line_views),
        reconciliations=tuple(reconciliation_items),
        discrepancies=ContractReconciliationDiscrepancySummaryView(
            total_count=int(discrepancy_counts["total"]),
            open_count=int(discrepancy_counts["open"]),
            resolved_count=int(discrepancy_counts["resolved"]),
            superseded_count=int(discrepancy_counts["superseded"]),
            open_blocking_count=int(discrepancy_counts["open_blocking"]),
            open_warning_count=int(discrepancy_counts["open_warning"]),
            open_info_count=int(discrepancy_counts["open_info"]),
        ),
        settlement_preparation_ids=tuple(sorted(preparation_ids)),
    )


def _drilldown_refs(
    lines: list[ReconciliationLine],
    receipts: list[ReconciliationReceipt],
    discrepancies: list[ReconciliationDiscrepancy],
) -> dict[str, tuple[uuid.UUID, ...]]:
    return {
        "contract_line_ids": tuple(
            sorted({line.contract_line_id for line in lines if line.contract_line_id is not None})
        ),
        "purchase_order_line_ids": tuple(
            sorted(
                {
                    line.purchase_order_line_id
                    for line in lines
                    if line.purchase_order_line_id is not None
                }
            )
        ),
        "receipt_ids": tuple(sorted({receipt.receipt_id for receipt in receipts})),
        "gate_entry_ids": tuple(sorted({receipt.gate_entry_id for receipt in receipts})),
        "weighbridge_ticket_ids": tuple(
            sorted({receipt.weighbridge_ticket_id for receipt in receipts})
        ),
        "quality_inspection_ids": tuple(
            sorted({receipt.quality_inspection_id for receipt in receipts})
        ),
        "quality_decision_ids": tuple(
            sorted({receipt.quality_decision_id for receipt in receipts})
        ),
        "quality_evaluation_ids": tuple(
            sorted({receipt.quality_evaluation_id for receipt in receipts})
        ),
        "specification_ids": tuple(sorted({receipt.specification_id for receipt in receipts})),
        "discrepancy_ids": tuple(sorted({item.id for item in discrepancies})),
    }


@dataclass
class _CurrencyBucket:
    draft_count: int = 0
    draft_amount: Decimal = Decimal("0.00")
    approved_count: int = 0
    approved_amount: Decimal = Decimal("0.00")
    prepared_count: int = 0
    prepared_amount: Decimal = Decimal("0.00")


@dataclass
class _ScopeBucket:
    ref_id: uuid.UUID
    branch_id: uuid.UUID
    currency: str
    contract_id: uuid.UUID | None = None
    draft_count: int = 0
    draft_amount: Decimal = Decimal("0.00")
    approved_count: int = 0
    approved_amount: Decimal = Decimal("0.00")
    prepared_count: int = 0
    prepared_amount: Decimal = Decimal("0.00")
    reconciliation_ids: set[uuid.UUID] = field(default_factory=set)
    preparation_ids: set[uuid.UUID] = field(default_factory=set)


def get_supplier_reconciliation_summary(
    session: SASession,
    supplier_party_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
) -> SupplierReconciliationSummaryView:
    supplier = get_party(session, supplier_party_id, org_id)
    if supplier is None:
        raise ReconciliationSupplierNotFoundError()
    reconciliations = ReconciliationRepository(session).list_in_org(
        org_id,
        supplier_party_id=supplier_party_id,
        branch_id=branch_id,
        statuses=(
            RECONCILIATION_STATUS_DRAFT,
            RECONCILIATION_STATUS_CALCULATED,
            RECONCILIATION_STATUS_APPROVED,
        ),
        limit=None,
        offset=0,
    )
    active_preparations = SettlementPreparationRepository(session).list_in_org(
        org_id,
        supplier_party_id=supplier_party_id,
        branch_id=branch_id,
        statuses=("prepared",),
        limit=None,
        offset=0,
    )
    preparations_by_reconciliation: dict[uuid.UUID, list[SettlementPreparation]] = defaultdict(list)
    for prep in active_preparations:
        preparations_by_reconciliation[prep.reconciliation_id].append(prep)

    calc_repo = ReconciliationCalculationRepository(session)
    line_repo = ReconciliationLineRepository(session)
    receipt_repo = ReconciliationReceiptRepository(session)
    discrepancy_repo = ReconciliationDiscrepancyRepository(session)
    calculations = calc_repo.list_for_reconciliations(org_id, [r.id for r in reconciliations])
    calculations_by_id = {calc.id: calc for calc in calculations}
    latest_calculation_by_reconciliation: dict[uuid.UUID, ReconciliationCalculation] = {}
    for calc in calculations:
        latest_calculation_by_reconciliation.setdefault(calc.reconciliation_id, calc)
    selected_calculation: dict[uuid.UUID, ReconciliationCalculation] = {}
    for reconciliation in reconciliations:
        calculation = None
        if (
            reconciliation.status == RECONCILIATION_STATUS_APPROVED
            and reconciliation.approved_calculation_id is not None
        ):
            calculation = calculations_by_id.get(reconciliation.approved_calculation_id)
        if calculation is None:
            calculation = latest_calculation_by_reconciliation.get(reconciliation.id)
        if calculation is not None:
            selected_calculation[reconciliation.id] = calculation
    calculation_ids = [calc.id for calc in selected_calculation.values()]
    lines_by_calculation: dict[uuid.UUID, list[ReconciliationLine]] = defaultdict(list)
    for line in line_repo.list_for_calculations(org_id, calculation_ids):
        lines_by_calculation[line.calculation_id].append(line)
    receipts_by_calculation: dict[uuid.UUID, list[ReconciliationReceipt]] = defaultdict(list)
    for receipt in receipt_repo.list_for_calculations(org_id, calculation_ids):
        receipts_by_calculation[receipt.calculation_id].append(receipt)
    discrepancies_by_calculation: dict[uuid.UUID, list[ReconciliationDiscrepancy]] = defaultdict(
        list
    )
    for disc in discrepancy_repo.list_for_calculations(org_id, calculation_ids):
        discrepancies_by_calculation[disc.calculation_id].append(disc)

    currencies_buckets: dict[str, _CurrencyBucket] = {}
    contract_buckets: dict[uuid.UUID, _ScopeBucket] = {}
    po_buckets: dict[uuid.UUID, _ScopeBucket] = {}
    reconciliation_items: list[SupplierReconciliationItemView] = []

    def currency_bucket(currency: str) -> _CurrencyBucket:
        return currencies_buckets.setdefault(currency, _CurrencyBucket())

    def contract_bucket(
        contract_ref: uuid.UUID, branch_ref: uuid.UUID, currency: str
    ) -> _ScopeBucket:
        return contract_buckets.setdefault(
            contract_ref, _ScopeBucket(contract_ref, branch_ref, currency)
        )

    def po_bucket(
        po_ref: uuid.UUID,
        contract_ref: uuid.UUID | None,
        branch_ref: uuid.UUID,
        currency: str,
    ) -> _ScopeBucket:
        return po_buckets.setdefault(
            po_ref,
            _ScopeBucket(po_ref, branch_ref, currency, contract_id=contract_ref),
        )

    for reconciliation in reconciliations:
        calculation = selected_calculation.get(reconciliation.id)
        amount = (
            Decimal("0.00") if calculation is None else Decimal(calculation.proposed_payable_amount)
        )
        bucket = currency_bucket(reconciliation.currency)
        if reconciliation.status == RECONCILIATION_STATUS_APPROVED:
            bucket.approved_count += 1
            bucket.approved_amount += amount
        else:
            bucket.draft_count += 1
            bucket.draft_amount += amount
        if reconciliation.contract_id is not None:
            c_bucket = contract_bucket(
                reconciliation.contract_id,
                reconciliation.branch_id,
                reconciliation.currency,
            )
            c_bucket.reconciliation_ids.add(reconciliation.id)
            if reconciliation.status == RECONCILIATION_STATUS_APPROVED:
                c_bucket.approved_count += 1
                c_bucket.approved_amount += amount
            else:
                c_bucket.draft_count += 1
                c_bucket.draft_amount += amount
        if reconciliation.purchase_order_id is not None:
            p_bucket = po_bucket(
                reconciliation.purchase_order_id,
                reconciliation.contract_id,
                reconciliation.branch_id,
                reconciliation.currency,
            )
            p_bucket.reconciliation_ids.add(reconciliation.id)
            if reconciliation.status == RECONCILIATION_STATUS_APPROVED:
                p_bucket.approved_count += 1
                p_bucket.approved_amount += amount
            else:
                p_bucket.draft_count += 1
                p_bucket.draft_amount += amount
        prep_ids = tuple(
            sorted(prep.id for prep in preparations_by_reconciliation.get(reconciliation.id, []))
        )
        if calculation is None:
            drilldown = _drilldown_refs([], [], [])
        else:
            drilldown = _drilldown_refs(
                lines_by_calculation.get(calculation.id, []),
                receipts_by_calculation.get(calculation.id, []),
                discrepancies_by_calculation.get(calculation.id, []),
            )
        reconciliation_items.append(
            SupplierReconciliationItemView(
                reconciliation_id=reconciliation.id,
                reconciliation_number=reconciliation.reconciliation_number,
                status=reconciliation.status,
                scope_type=reconciliation.scope_type,
                branch_id=reconciliation.branch_id,
                contract_id=reconciliation.contract_id,
                purchase_order_id=reconciliation.purchase_order_id,
                currency=reconciliation.currency,
                calculation_id=None if calculation is None else calculation.id,
                calculation_version=None if calculation is None else calculation.version_no,
                proposed_payable_amount=amount,
                approved_at=reconciliation.approved_at,
                settlement_preparation_ids=prep_ids,
                contract_line_ids=drilldown["contract_line_ids"],
                purchase_order_line_ids=drilldown["purchase_order_line_ids"],
                receipt_ids=drilldown["receipt_ids"],
                gate_entry_ids=drilldown["gate_entry_ids"],
                weighbridge_ticket_ids=drilldown["weighbridge_ticket_ids"],
                quality_inspection_ids=drilldown["quality_inspection_ids"],
                quality_decision_ids=drilldown["quality_decision_ids"],
                quality_evaluation_ids=drilldown["quality_evaluation_ids"],
                specification_ids=drilldown["specification_ids"],
                discrepancy_ids=drilldown["discrepancy_ids"],
            )
        )

    preparation_items: list[SupplierSettlementPreparationItemView] = []
    for prep in active_preparations:
        amount = Decimal(prep.proposed_payable_amount)
        bucket = currency_bucket(prep.currency)
        bucket.prepared_count += 1
        bucket.prepared_amount += amount
        if prep.contract_id is not None:
            c_bucket = contract_bucket(prep.contract_id, prep.branch_id, prep.currency)
            c_bucket.prepared_count += 1
            c_bucket.prepared_amount += amount
            c_bucket.preparation_ids.add(prep.id)
        if prep.purchase_order_id is not None:
            p_bucket = po_bucket(
                prep.purchase_order_id,
                prep.contract_id,
                prep.branch_id,
                prep.currency,
            )
            p_bucket.prepared_count += 1
            p_bucket.prepared_amount += amount
            p_bucket.preparation_ids.add(prep.id)
        preparation_items.append(
            SupplierSettlementPreparationItemView(
                preparation_id=prep.id,
                preparation_number=prep.preparation_number,
                reconciliation_id=prep.reconciliation_id,
                status=prep.status,
                branch_id=prep.branch_id,
                contract_id=prep.contract_id,
                purchase_order_id=prep.purchase_order_id,
                currency=prep.currency,
                proposed_payable_amount=amount,
                prepared_at=prep.prepared_at,
            )
        )

    currencies = tuple(
        SupplierReconciliationCurrencySummaryView(
            currency=currency,
            draft_reconciliation_count=bucket.draft_count,
            draft_reconciliation_amount=bucket.draft_amount,
            approved_reconciliation_count=bucket.approved_count,
            approved_reconciliation_amount=bucket.approved_amount,
            prepared_settlement_count=bucket.prepared_count,
            prepared_settlement_amount=bucket.prepared_amount,
            actual_payments_amount=None,
            actual_payments_status=_ACTUAL_PAYMENTS_STATUS,
        )
        for currency, bucket in sorted(currencies_buckets.items())
    )
    contracts = tuple(
        SupplierContractSummaryView(
            contract_id=bucket.ref_id,
            branch_id=bucket.branch_id,
            currency=bucket.currency,
            draft_reconciliation_count=bucket.draft_count,
            draft_reconciliation_amount=bucket.draft_amount,
            approved_reconciliation_count=bucket.approved_count,
            approved_reconciliation_amount=bucket.approved_amount,
            prepared_settlement_count=bucket.prepared_count,
            prepared_settlement_amount=bucket.prepared_amount,
            reconciliation_ids=tuple(sorted(bucket.reconciliation_ids)),
            settlement_preparation_ids=tuple(sorted(bucket.preparation_ids)),
        )
        for _, bucket in sorted(contract_buckets.items(), key=lambda pair: str(pair[0]))
    )
    purchase_orders = tuple(
        SupplierPurchaseOrderSummaryView(
            purchase_order_id=bucket.ref_id,
            contract_id=bucket.contract_id,
            branch_id=bucket.branch_id,
            currency=bucket.currency,
            draft_reconciliation_count=bucket.draft_count,
            draft_reconciliation_amount=bucket.draft_amount,
            approved_reconciliation_count=bucket.approved_count,
            approved_reconciliation_amount=bucket.approved_amount,
            prepared_settlement_count=bucket.prepared_count,
            prepared_settlement_amount=bucket.prepared_amount,
            reconciliation_ids=tuple(sorted(bucket.reconciliation_ids)),
            settlement_preparation_ids=tuple(sorted(bucket.preparation_ids)),
        )
        for _, bucket in sorted(po_buckets.items(), key=lambda pair: str(pair[0]))
    )
    return SupplierReconciliationSummaryView(
        supplier_party_id=supplier_party_id,
        branch_id=branch_id,
        currencies=currencies,
        contracts=contracts,
        purchase_orders=purchase_orders,
        reconciliations=tuple(reconciliation_items),
        settlement_preparations=tuple(preparation_items),
        actual_payments_amount=None,
        actual_payments_status=_ACTUAL_PAYMENTS_STATUS,
    )
