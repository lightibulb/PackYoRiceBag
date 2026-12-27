"""P3.5 reconciliation and settlement command handlers.

One handler = one transaction. Lock order matches P3.4:
reconciliation -> relevant receipts (sorted by id) -> gate -> ticket ->
inspection -> decision -> purchase order -> contract allocation advisory ->
contract. Settlements additionally serialize on a scope advisory lock.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.mdm import get_party, get_unit
from pyrb.modules.org import get_branch
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    ContractNotFoundError,
    DiscrepancyAlreadyResolvedError,
    DiscrepancyNotResolvableError,
    DiscrepancyRequiresUpstreamCorrectionError,
    DuplicateSettlementPreparationError,
    IdempotencyConflictError,
    InvalidTransitionError,
    ProcurementInvalidError,
    PurchaseOrderNotFoundError,
    ReconciliationCalculationInvalidError,
    ReconciliationCommitmentNotEligibleError,
    ReconciliationDiscrepancyNotFoundError,
    ReconciliationDuplicateError,
    ReconciliationInvalidError,
    ReconciliationNoPostedReceiptsError,
    ReconciliationNotCalculatedError,
    ReconciliationNotEditableError,
    ReconciliationNotFoundError,
    ReconciliationPricingInvalidError,
    ReconciliationStaleError,
    ReconciliationSupersedeNotAllowedError,
    SettlementPreparationNotCancellableError,
    SettlementPreparationNotFoundError,
    SettlementReconciliationNotApprovedError,
    UnresolvedBlockingDiscrepancyError,
)
from pyrb.modules.procurement.domain.reconciliation_rules import (
    RECONCILIATION_STATUS_APPROVED,
    RECONCILIATION_STATUS_CALCULATED,
    RECONCILIATION_STATUS_CANCELLED,
    RECONCILIATION_STATUS_DRAFT,
    RECONCILIATION_STATUS_SUPERSEDED,
    SCOPE_CONTRACT,
    SCOPE_PURCHASE_ORDER,
    SETTLEMENT_STATUS_CANCELLED,
    SETTLEMENT_STATUS_PREPARED,
    LineTerms,
    ReceiptFact,
    calculate_reconciliation,
    normalize_currency,
    reconcile_transition,
    requires_upstream_correction,
    settlement_transition,
)
from pyrb.modules.procurement.domain.rules import (
    CONSUMING_PO_STATUSES,
    CONTRACT_STATUS_APPROVED,
    normalize_optional_text,
    normalize_required_text,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityEvaluation,
    QualityInspection,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    QualityDecisionRepository,
    QualityEvaluationRepository,
    QualityInspectionRepository,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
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
    DocumentSequenceRepository,
    GateEntryRepository,
    IdempotencyRepository,
    PurchaseOrderLineRepository,
    PurchaseOrderRepository,
    WeighbridgeTicketRepository,
    lock_contract_allocation,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeTicket,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_RECONCILIATION_APPROVED,
    PROCUREMENT_RECONCILIATION_CALCULATED,
    PROCUREMENT_RECONCILIATION_CANCELLED,
    PROCUREMENT_RECONCILIATION_CREATED,
    PROCUREMENT_RECONCILIATION_DISCREPANCY_RESOLVED,
    PROCUREMENT_RECONCILIATION_DISCREPANCY_SUPERSEDED,
    PROCUREMENT_RECONCILIATION_SUPERSEDED,
    PROCUREMENT_SETTLEMENT_PREPARATION_CANCELLED,
    PROCUREMENT_SETTLEMENT_PREPARATION_PREPARED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"
_RECON_NUMBER_UQ = "uq_reconciliation_org_number"
_RECON_DUPLICATE_INDEXES = frozenset(
    {
        "uq_reconciliation_live_po",
        "uq_reconciliation_live_contract",
        "uq_reconciliation_approved_po",
        "uq_reconciliation_approved_contract",
        "uq_reconciliation_active_po",
        "uq_reconciliation_active_contract",
    }
)
_DISCREPANCY_KEY_UQ = "uq_reconciliation_discrepancy_key"
_SETTLEMENT_NUMBER_UQ = "uq_settlement_preparation_org_number"
_SETTLEMENT_DUPLICATE_INDEXES = frozenset(
    {
        "uq_settlement_preparation_active_reconciliation",
        "uq_settlement_preparation_active_calculation",
    }
)
_ELIGIBLE_OUTCOMES = frozenset({"accepted", "conditionally_accepted"})
_UPDATABLE_NOTES_MAX = 2000
_EVIDENCE_REF_MAX = 255


# --- audit helpers ----------------------------------------------------------


def _reconciliation_resource(reconciliation_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_reconciliation", id=str(reconciliation_id))


def _discrepancy_resource(discrepancy_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_reconciliation_discrepancy", id=str(discrepancy_id))


def _settlement_resource(preparation_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_settlement_preparation", id=str(preparation_id))


def _audit_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    reconciliation: Reconciliation,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "reconciliation_id": str(reconciliation.id),
        "reconciliation_number": reconciliation.reconciliation_number,
        "status": reconciliation.status,
        "scope_type": reconciliation.scope_type,
        "branch_id": str(reconciliation.branch_id),
        "supplier_party_id": str(reconciliation.supplier_party_id),
        "currency": reconciliation.currency,
        "reconciliation_date": reconciliation.reconciliation_date.isoformat(),
        "version": reconciliation.version,
    }
    if reconciliation.contract_id is not None:
        payload["contract_id"] = str(reconciliation.contract_id)
    if reconciliation.purchase_order_id is not None:
        payload["purchase_order_id"] = str(reconciliation.purchase_order_id)
    if reconciliation.approved_calculation_id is not None:
        payload["approved_calculation_id"] = str(reconciliation.approved_calculation_id)
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=reconciliation.organization_id,
            branch_id=reconciliation.branch_id,
            resource=_reconciliation_resource(reconciliation.id),
            metadata=payload,
        )
    )


def _audit_discrepancy(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    discrepancy: ReconciliationDiscrepancy,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "discrepancy_id": str(discrepancy.id),
        "reconciliation_id": str(discrepancy.reconciliation_id),
        "calculation_id": str(discrepancy.calculation_id),
        "calculation_line_id": None
        if discrepancy.calculation_line_id is None
        else str(discrepancy.calculation_line_id),
        "source_receipt_id": None
        if discrepancy.source_receipt_id is None
        else str(discrepancy.source_receipt_id),
        "discrepancy_key": discrepancy.discrepancy_key,
        "discrepancy_type": discrepancy.discrepancy_type,
        "severity": discrepancy.severity,
        "value_kind": discrepancy.value_kind,
        "status": discrepancy.status,
        "branch_id": str(discrepancy.branch_id),
    }
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=discrepancy.organization_id,
            branch_id=discrepancy.branch_id,
            resource=_discrepancy_resource(discrepancy.id),
            metadata=payload,
        )
    )


def _audit_settlement(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    preparation: SettlementPreparation,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "settlement_preparation_id": str(preparation.id),
        "preparation_number": preparation.preparation_number,
        "status": preparation.status,
        "reconciliation_id": str(preparation.reconciliation_id),
        "calculation_id": str(preparation.calculation_id),
        "supplier_party_id": str(preparation.supplier_party_id),
        "branch_id": str(preparation.branch_id),
        "currency": preparation.currency,
        "gross_commercial_amount": format(Decimal(preparation.gross_commercial_amount), "f"),
        "approved_adjustment_amount": format(Decimal(preparation.approved_adjustment_amount), "f"),
        "proposed_payable_amount": format(Decimal(preparation.proposed_payable_amount), "f"),
        "payment_executed": False,
    }
    if preparation.contract_id is not None:
        payload["contract_id"] = str(preparation.contract_id)
    if preparation.purchase_order_id is not None:
        payload["purchase_order_id"] = str(preparation.purchase_order_id)
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=preparation.organization_id,
            branch_id=preparation.branch_id,
            resource=_settlement_resource(preparation.id),
            metadata=payload,
        )
    )


# --- generic idempotency/error helpers -------------------------------------


def _idempotent_row[RowT](
    session: SASession,
    *,
    org_id: uuid.UUID,
    operation: str,
    key: str | None,
    digest: str,
    getter: Callable[[uuid.UUID], RowT | None],
) -> RowT | None:
    existing = common.idempotency_lookup(session, org_id, operation, key, digest)
    if existing is None:
        return None
    row = getter(existing.resource_id)
    if row is None:
        raise IdempotencyConflictError()
    return row


def _raise_integrity(exc: IntegrityError, *, key: str | None = None) -> None:
    name = integrity_constraint_name(exc)
    if name in _RECON_DUPLICATE_INDEXES:
        raise ReconciliationDuplicateError() from exc
    if name in _SETTLEMENT_DUPLICATE_INDEXES:
        raise DuplicateSettlementPreparationError() from exc
    if name in (_RECON_NUMBER_UQ, _SETTLEMENT_NUMBER_UQ):
        raise ProcurementInvalidError("Document number conflict; retry the operation.") from exc
    if name == _DISCREPANCY_KEY_UQ:
        raise ProcurementInvalidError("Duplicate reconciliation discrepancy key.") from exc
    if key is not None and name == _IDEMPOTENCY_UQ:
        raise IdempotencyConflictError() from exc
    raise exc


def _target_terms_from_po_line(line: PurchaseOrderLine, currency: str) -> LineTerms:
    return LineTerms(
        line_type="purchase_order_line",
        line_id=line.id,
        line_number=line.line_number,
        contract_line_id=line.contract_line_id,
        purchase_order_line_id=line.id,
        product_id=line.product_id,
        product_variant_id=line.product_variant_id,
        contracted_quantity=Decimal(line.ordered_quantity),
        unit_id=line.unit_id,
        unit_code_snapshot=line.unit_code_snapshot,
        unit_factor_snapshot=Decimal(line.unit_factor_snapshot),
        price_basis_quantity=Decimal(line.price_basis_quantity),
        price_basis_unit_id=line.price_basis_unit_id,
        price_basis_unit_code_snapshot=line.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(line.price_basis_unit_factor_snapshot),
        dimension_code=line.dimension_code,
        unit_price=Decimal(line.unit_price),
        quantity_tolerance_percent=None,
        currency=currency,
    )


def _target_terms_from_contract_line(line: ContractLine, currency: str) -> LineTerms:
    return LineTerms(
        line_type="contract_line",
        line_id=line.id,
        line_number=line.line_number,
        contract_line_id=line.id,
        purchase_order_line_id=None,
        product_id=line.product_id,
        product_variant_id=line.product_variant_id,
        contracted_quantity=Decimal(line.contracted_quantity),
        unit_id=line.unit_id,
        unit_code_snapshot=line.unit_code_snapshot,
        unit_factor_snapshot=Decimal(line.unit_factor_snapshot),
        price_basis_quantity=Decimal(line.price_basis_quantity),
        price_basis_unit_id=line.price_basis_unit_id,
        price_basis_unit_code_snapshot=line.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(line.price_basis_unit_factor_snapshot),
        dimension_code=line.dimension_code,
        unit_price=Decimal(line.unit_price),
        quantity_tolerance_percent=None
        if line.quantity_tolerance_percent is None
        else Decimal(line.quantity_tolerance_percent),
        currency=currency,
    )


# --- target resolution ------------------------------------------------------


def _resolve_target(
    session: SASession,
    org_id: uuid.UUID,
    *,
    scope_type: str,
    purchase_order_id: uuid.UUID | None,
    contract_id: uuid.UUID | None,
) -> dict[str, Any]:
    if scope_type not in (SCOPE_PURCHASE_ORDER, SCOPE_CONTRACT):
        raise ReconciliationInvalidError("scope_type must be purchase_order or contract.")
    if scope_type == SCOPE_CONTRACT:
        if contract_id is None or purchase_order_id is not None:
            raise ReconciliationInvalidError(
                "A contract reconciliation requires contract_id and no purchase_order_id."
            )
    else:
        if purchase_order_id is None:
            raise ReconciliationInvalidError(
                "A purchase-order reconciliation requires purchase_order_id."
            )
    po: PurchaseOrder | None = None
    contract: Contract | None = None
    if scope_type == SCOPE_PURCHASE_ORDER:
        if purchase_order_id is None:
            raise ReconciliationInvalidError(
                "A purchase-order reconciliation requires purchase_order_id."
            )
        po = PurchaseOrderRepository(session).get_in_org(purchase_order_id, org_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.status not in CONSUMING_PO_STATUSES:
            raise ReconciliationCommitmentNotEligibleError()
        resolved_contract_id = po.contract_id
        if contract_id is not None and resolved_contract_id != contract_id:
            raise ReconciliationInvalidError(
                "The contract reference does not match the purchase order commitment."
            )
        if resolved_contract_id is not None:
            contract = ContractRepository(session).get_in_org(resolved_contract_id, org_id)
            if contract is None or contract.status not in (
                CONTRACT_STATUS_APPROVED,
                "closed",
            ):
                raise ReconciliationCommitmentNotEligibleError()
        branch_id = po.branch_id
        supplier_id = po.supplier_party_id
        currency = normalize_currency(po.currency)
    else:
        if contract_id is None:
            raise ReconciliationInvalidError("A contract reconciliation requires contract_id.")
        contract = ContractRepository(session).get_in_org(contract_id, org_id)
        if contract is None:
            raise ContractNotFoundError()
        if contract.status not in (CONTRACT_STATUS_APPROVED, "closed"):
            raise ReconciliationCommitmentNotEligibleError()
        resolved_contract_id = contract.id
        branch_id = contract.branch_id
        supplier_id = contract.supplier_party_id
        currency = normalize_currency(contract.currency)
    branch = get_branch(session, branch_id, org_id)
    if branch is None or branch.status != "active":
        raise ReconciliationCommitmentNotEligibleError()
    if contract is not None and (
        contract.branch_id != branch_id
        or contract.supplier_party_id != supplier_id
        or normalize_currency(contract.currency) != currency
    ):
        raise ReconciliationCommitmentNotEligibleError()
    supplier = get_party(session, supplier_id, org_id)
    if supplier is None or supplier.status != "active":
        raise ReconciliationCommitmentNotEligibleError()
    return {
        "branch_id": branch_id,
        "supplier_party_id": supplier_id,
        "contract_id": resolved_contract_id,
        "purchase_order_id": po.id if po is not None else None,
        "currency": currency,
        "purchase_order": po,
        "contract": contract,
    }


def _validate_reconciliation_date(value: date | None) -> date:
    today = datetime.now(UTC).date()
    if value is None:
        return today
    if value > today:
        raise ReconciliationInvalidError("reconciliation_date must not be in the future.")
    return value


# --- source loading / calculation -------------------------------------------


def _validate_unit_snapshots(session: SASession, org_id: uuid.UUID, lines: list[LineTerms]) -> None:
    for terms in lines:
        unit = get_unit(session, terms.unit_id, org_id)
        basis_unit = get_unit(session, terms.price_basis_unit_id, org_id)
        if (
            unit is None
            or basis_unit is None
            or unit.dimension_code != "mass"
            or basis_unit.dimension_code != "mass"
            or Decimal(unit.factor_to_canonical) != Decimal(terms.unit_factor_snapshot)
            or Decimal(basis_unit.factor_to_canonical)
            != Decimal(terms.price_basis_unit_factor_snapshot)
        ):
            raise ReconciliationPricingInvalidError(
                "Procurement line unit snapshots are inconsistent with the unit catalogue."
            )


def _load_receipt_sources(
    session: SASession,
    org_id: uuid.UUID,
    reconciliation: Reconciliation,
    *,
    lock: bool,
) -> tuple[list[ReceiptFact], dict[uuid.UUID, PurchaseReceipt]]:
    receipts = PurchaseReceiptRepository(session).list_for_reconciliation_scope(
        org_id,
        scope_type=reconciliation.scope_type,
        purchase_order_id=reconciliation.purchase_order_id,
        contract_id=reconciliation.contract_id,
        lock=lock,
    )
    receipts_by_id = {item.id: item for item in receipts}
    facts: list[ReceiptFact] = []
    gate_repo = GateEntryRepository(session)
    ticket_repo = WeighbridgeTicketRepository(session)
    inspection_repo = QualityInspectionRepository(session)
    decision_repo = QualityDecisionRepository(session)
    evaluation_repo = QualityEvaluationRepository(session)
    for receipt in receipts:
        if receipt.status == "reversed":
            facts.append(
                ReceiptFact(
                    receipt_id=receipt.id,
                    receipt_number=receipt.receipt_number,
                    receipt_date=receipt.receipt_date,
                    status=receipt.status,
                    supplier_party_id=receipt.supplier_party_id,
                    product_id=receipt.product_id,
                    product_variant_id=receipt.product_variant_id,
                    contract_id=receipt.contract_id,
                    purchase_order_id=receipt.purchase_order_id,
                    purchase_order_line_id=receipt.purchase_order_line_id,
                    contract_line_id=receipt.contract_line_id,
                    unit_code=receipt.unit_code,
                    physical_quantity=Decimal(receipt.physical_quantity),
                    inventory_quantity=Decimal(receipt.inventory_quantity),
                    quality_adjusted_quantity=Decimal(receipt.quality_adjusted_quantity),
                    quality_snapshot=dict(receipt.quality_snapshot),
                    ticket_physical_quantity=None,
                    ticket_status=None,
                    ticket_voided=False,
                    decision_outcome=None,
                    decision_authoritative=None,
                    evaluation_physical_net_load=None,
                    evaluation_quality_adjusted_quantity=None,
                    source_evidence_valid=False,
                )
            )
            continue
        gate: GateEntry | None = (
            gate_repo.get_for_update(receipt.gate_entry_id, org_id)
            if lock
            else gate_repo.get_in_org(receipt.gate_entry_id, org_id)
        )
        ticket: WeighbridgeTicket | None = (
            ticket_repo.get_for_update(receipt.weighbridge_ticket_id, org_id)
            if lock
            else ticket_repo.get_in_org(receipt.weighbridge_ticket_id, org_id)
        )
        inspection: QualityInspection | None = (
            inspection_repo.get_for_update(receipt.quality_inspection_id, org_id)
            if lock
            else inspection_repo.get_in_org(receipt.quality_inspection_id, org_id)
        )
        decision: QualityDecision | None = (
            decision_repo.get_for_update(receipt.quality_inspection_id, org_id)
            if lock
            else decision_repo.get_for_inspection(receipt.quality_inspection_id, org_id)
        )
        evaluation: QualityEvaluation | None = evaluation_repo.get_in_org(
            receipt.quality_evaluation_id, org_id
        )
        decision_authoritative = bool(
            decision is not None
            and decision.is_authoritative
            and decision.superseded_at is None
            and decision.inspection_id == receipt.quality_inspection_id
            and decision.weighbridge_ticket_id == receipt.weighbridge_ticket_id
        )
        ticket_valid = bool(
            ticket is not None
            and ticket.organization_id == org_id
            and ticket.gate_entry_id == receipt.gate_entry_id
            and ticket.status == "finalized"
            and ticket.voided_at is None
            and ticket.net_load_weight is not None
            and Decimal(ticket.net_load_weight) > 0
        )
        inspection_valid = bool(
            inspection is not None
            and inspection.organization_id == org_id
            and inspection.status == "finalized"
            and inspection.gate_entry_id == receipt.gate_entry_id
            and inspection.weighbridge_ticket_id == receipt.weighbridge_ticket_id
        )
        evaluation_valid = bool(
            evaluation is not None
            and inspection is not None
            and evaluation.inspection_id == inspection.id
        )
        decision_eval_valid = bool(
            decision is not None
            and decision.evaluation_id == receipt.quality_evaluation_id
            and decision.outcome in _ELIGIBLE_OUTCOMES
        )
        source_valid = bool(
            gate is not None
            and ticket_valid
            and inspection_valid
            and evaluation_valid
            and decision_authoritative
            and decision_eval_valid
        )
        facts.append(
            ReceiptFact(
                receipt_id=receipt.id,
                receipt_number=receipt.receipt_number,
                receipt_date=receipt.receipt_date,
                status=receipt.status,
                supplier_party_id=receipt.supplier_party_id,
                product_id=receipt.product_id,
                product_variant_id=receipt.product_variant_id,
                contract_id=receipt.contract_id,
                purchase_order_id=receipt.purchase_order_id,
                purchase_order_line_id=receipt.purchase_order_line_id,
                contract_line_id=receipt.contract_line_id,
                unit_code=receipt.unit_code,
                physical_quantity=Decimal(receipt.physical_quantity),
                inventory_quantity=Decimal(receipt.inventory_quantity),
                quality_adjusted_quantity=Decimal(receipt.quality_adjusted_quantity),
                quality_snapshot=dict(receipt.quality_snapshot),
                ticket_physical_quantity=None
                if ticket is None or ticket.net_load_weight is None
                else Decimal(ticket.net_load_weight),
                ticket_status=None if ticket is None else ticket.status,
                ticket_voided=bool(ticket is not None and ticket.voided_at is not None),
                decision_outcome=None if decision is None else decision.outcome,
                decision_authoritative=decision_authoritative,
                evaluation_physical_net_load=None
                if evaluation is None
                else Decimal(evaluation.physical_net_load),
                evaluation_quality_adjusted_quantity=None
                if evaluation is None
                else Decimal(evaluation.quality_adjusted_quantity),
                source_evidence_valid=source_valid,
            )
        )
    return facts, receipts_by_id


def _load_and_calculate(
    session: SASession,
    org_id: uuid.UUID,
    reconciliation: Reconciliation,
    *,
    lock: bool,
    require_posted_receipts: bool,
) -> tuple[Any, dict[uuid.UUID, PurchaseReceipt]]:
    receipt_facts, receipts_by_id = _load_receipt_sources(
        session, org_id, reconciliation, lock=lock
    )
    po: PurchaseOrder | None = None
    contract: Contract | None = None
    if reconciliation.purchase_order_id is not None:
        po = (
            PurchaseOrderRepository(session).get_for_update(
                reconciliation.purchase_order_id, org_id
            )
            if lock
            else PurchaseOrderRepository(session).get_in_org(
                reconciliation.purchase_order_id, org_id
            )
        )
        if po is None or po.status not in CONSUMING_PO_STATUSES:
            raise ReconciliationCommitmentNotEligibleError()
        if (
            po.branch_id != reconciliation.branch_id
            or po.supplier_party_id != reconciliation.supplier_party_id
            or normalize_currency(po.currency) != reconciliation.currency
            or po.contract_id != reconciliation.contract_id
        ):
            raise ReconciliationCommitmentNotEligibleError()
    if reconciliation.contract_id is not None:
        if lock:
            lock_contract_allocation(session, reconciliation.contract_id)
        contract = (
            ContractRepository(session).get_for_update(reconciliation.contract_id, org_id)
            if lock
            else ContractRepository(session).get_in_org(reconciliation.contract_id, org_id)
        )
        if contract is None or contract.status not in (
            CONTRACT_STATUS_APPROVED,
            "closed",
        ):
            raise ReconciliationCommitmentNotEligibleError()
        if (
            contract.branch_id != reconciliation.branch_id
            or contract.supplier_party_id != reconciliation.supplier_party_id
            or normalize_currency(contract.currency) != reconciliation.currency
        ):
            raise ReconciliationCommitmentNotEligibleError()
    if reconciliation.scope_type == SCOPE_PURCHASE_ORDER:
        if po is None:
            raise ReconciliationCommitmentNotEligibleError()
        po_lines = PurchaseOrderLineRepository(session).list_for_order(po.id, org_id)
        if not po_lines:
            raise ReconciliationCalculationInvalidError("Purchase order has no lines to reconcile.")
        lines = [
            _target_terms_from_po_line(item, normalize_currency(po.currency)) for item in po_lines
        ]
        contract_map: dict[Any, LineTerms] = {}
        contract_line_ids = [
            item.contract_line_id for item in po_lines if item.contract_line_id is not None
        ]
        contract_lines_by_id = ContractLineRepository(session).by_ids(org_id, contract_line_ids)
        for po_line in po_lines:
            if po_line.contract_line_id is None:
                continue
            contract_line = contract_lines_by_id.get(po_line.contract_line_id)
            if contract_line is not None:
                contract_map[po_line.id] = _target_terms_from_contract_line(
                    contract_line,
                    normalize_currency(contract.currency)
                    if contract is not None
                    else normalize_currency(po.currency),
                )
    else:
        if contract is None:
            raise ReconciliationCommitmentNotEligibleError()
        contract_lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
        if not contract_lines:
            raise ReconciliationCalculationInvalidError("Contract has no lines to reconcile.")
        lines = [
            _target_terms_from_contract_line(item, normalize_currency(contract.currency))
            for item in contract_lines
        ]
        contract_map = {}
    _validate_unit_snapshots(session, org_id, [*lines, *list(contract_map.values())])
    if require_posted_receipts and not any(fact.status == "posted" for fact in receipt_facts):
        raise ReconciliationNoPostedReceiptsError()
    source_meta: dict[str, Any] = {
        "scope_type": reconciliation.scope_type,
        "branch_id": str(reconciliation.branch_id),
        "contract_id": None
        if reconciliation.contract_id is None
        else str(reconciliation.contract_id),
        "purchase_order_id": None
        if reconciliation.purchase_order_id is None
        else str(reconciliation.purchase_order_id),
        "contract_status": None if contract is None else contract.status,
        "contract_revision": None if contract is None else contract.revision,
        "contract_version": None if contract is None else contract.version,
        "purchase_order_status": None if po is None else po.status,
        "purchase_order_version": None if po is None else po.version,
    }
    result = calculate_reconciliation(
        lines=lines,
        receipts=receipt_facts,
        supplier_party_id=reconciliation.supplier_party_id,
        currency=reconciliation.currency,
        contract_lines_for_po=contract_map,
        source_meta=source_meta,
    )
    return result, receipts_by_id


# --- create -----------------------------------------------------------------


def handle_create_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    scope_type: str,
    purchase_order_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    reconciliation_date: date | None = None,
    notes: str | None = None,
    idempotency_key: str | None = None,
) -> Reconciliation:
    if not context.has(perms.RECONCILIATIONS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    business_date = _validate_reconciliation_date(reconciliation_date)
    cleaned_notes = normalize_optional_text(notes, field="notes", max_length=_UPDATABLE_NOTES_MAX)
    digest = common.request_hash(
        {
            "scope_type": scope_type,
            "purchase_order_id": None if purchase_order_id is None else str(purchase_order_id),
            "contract_id": None if contract_id is None else str(contract_id),
            "reconciliation_date": business_date.isoformat(),
            "notes": cleaned_notes,
        }
    )
    repo = ReconciliationRepository(session)

    def _get(reconciliation_id: uuid.UUID) -> Reconciliation | None:
        return repo.get_in_org(reconciliation_id, org_id)

    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.create",
        key=key,
        digest=digest,
        getter=_get,
    )
    if existing is not None:
        return existing
    target = _resolve_target(
        session,
        org_id,
        scope_type=scope_type,
        purchase_order_id=purchase_order_id,
        contract_id=contract_id,
    )
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.create",
        key=key,
        digest=digest,
        getter=_get,
    )
    if existing is not None:
        return existing
    active = (
        repo.active_for_po(org_id, target["purchase_order_id"])
        if scope_type == SCOPE_PURCHASE_ORDER
        else repo.active_for_contract(org_id, target["contract_id"])
    )
    if active is not None:
        existing = _idempotent_row(
            session,
            org_id=org_id,
            operation="reconciliation.create",
            key=key,
            digest=digest,
            getter=_get,
        )
        if existing is not None:
            return existing
        raise ReconciliationDuplicateError()
    period_key = str(business_date.year)
    sequence = DocumentSequenceRepository(session).next_number(org_id, "reconciliation", period_key)
    row = Reconciliation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=target["branch_id"],
        reconciliation_number=common.document_number("reconciliation", period_key, sequence),
        scope_type=scope_type,
        supplier_party_id=target["supplier_party_id"],
        contract_id=target["contract_id"],
        purchase_order_id=target["purchase_order_id"],
        currency=target["currency"],
        status=RECONCILIATION_STATUS_DRAFT,
        reconciliation_date=business_date,
        notes=cleaned_notes,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    common.idempotency_stage(session, org_id, "reconciliation.create", key, digest, row.id)
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_CREATED,
        reconciliation=row,
        metadata={"previous_status": None, "resulting_status": row.status},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "reconciliation.create", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
                raise IdempotencyConflictError() from exc
        _raise_integrity(exc, key=key)
    return row


# --- calculate --------------------------------------------------------------


def _calculation_audit_summary(
    session: SASession,
    org_id: uuid.UUID,
    calculation: ReconciliationCalculation,
) -> dict[str, Any]:
    lines = ReconciliationLineRepository(session).list_for_calculation(org_id, calculation.id)
    receipts = ReconciliationReceiptRepository(session).list_for_calculation(org_id, calculation.id)
    adjustments = ReconciliationAdjustmentRepository(session).list_for_calculation(
        org_id, calculation.id
    )
    discrepancies = ReconciliationDiscrepancyRepository(session).list_for_calculation(
        org_id, calculation.id, limit=10000, offset=0
    )

    def _total(attribute: str) -> str:
        value = sum((Decimal(getattr(line, attribute)) for line in lines), Decimal("0"))
        return format(value, "f")

    def _ids(values: Any) -> list[str]:
        return sorted({str(value) for value in values if value is not None})

    return {
        "calculation_id": str(calculation.id),
        "calculation_version": calculation.version_no,
        "currency": calculation.currency,
        "source_fingerprint": calculation.source_fingerprint,
        "gross_commercial_amount": format(Decimal(calculation.gross_commercial_amount), "f"),
        "approved_adjustment_amount": format(Decimal(calculation.approved_adjustment_amount), "f"),
        "proposed_payable_amount": format(Decimal(calculation.proposed_payable_amount), "f"),
        "quantities": {
            "contracted_quantity_kg": _total("contracted_quantity_kg"),
            "allowed_quantity_kg": _total("allowed_quantity_kg"),
            "weighed_quantity_kg": _total("weighed_quantity_kg"),
            "inspected_quantity_kg": _total("inspected_quantity_kg"),
            "accepted_physical_quantity_kg": _total("accepted_physical_quantity_kg"),
            "posted_inventory_quantity_kg": _total("posted_inventory_quantity_kg"),
            "commercial_payable_quantity_kg": _total("commercial_payable_quantity_kg"),
            "quality_deduction_quantity_kg": _total("quality_deduction_quantity_kg"),
            "remaining_contractual_quantity_kg": _total("remaining_contractual_quantity_kg"),
            "outstanding_quantity_kg": _total("outstanding_quantity_kg"),
            "over_received_quantity_kg": _total("over_received_quantity_kg"),
            "reversed_quantity_kg": _total("reversed_quantity_kg"),
        },
        "references": {
            "line_ids": _ids(line.id for line in lines),
            "contract_line_ids": _ids(line.contract_line_id for line in lines),
            "purchase_order_line_ids": _ids(line.purchase_order_line_id for line in lines),
            "receipt_ids": _ids(receipt.receipt_id for receipt in receipts),
            "gate_entry_ids": _ids(receipt.gate_entry_id for receipt in receipts),
            "weighbridge_ticket_ids": _ids(receipt.weighbridge_ticket_id for receipt in receipts),
            "quality_inspection_ids": _ids(receipt.quality_inspection_id for receipt in receipts),
            "quality_decision_ids": _ids(receipt.quality_decision_id for receipt in receipts),
            "quality_evaluation_ids": _ids(receipt.quality_evaluation_id for receipt in receipts),
            "specification_ids": _ids(receipt.specification_id for receipt in receipts),
            "adjustment_ids": _ids(item.id for item in adjustments),
            "discrepancy_ids": _ids(item.id for item in discrepancies),
        },
        "discrepancy_counts": {
            "total": len(discrepancies),
            "open": sum(1 for item in discrepancies if item.status == "open"),
            "resolved": sum(1 for item in discrepancies if item.status == "resolved"),
            "superseded": sum(1 for item in discrepancies if item.status == "superseded"),
            "open_blocking": sum(
                1 for item in discrepancies if item.status == "open" and item.severity == "blocking"
            ),
        },
    }


def _persist_calculation(
    session: SASession,
    context: AuthorizationContext,
    reconciliation: Reconciliation,
    result: Any,
    receipts_by_id: dict[uuid.UUID, PurchaseReceipt],
    *,
    previous: ReconciliationCalculation | None,
) -> tuple[ReconciliationCalculation, list[uuid.UUID]]:
    org_id = reconciliation.organization_id
    now = datetime.now(UTC)
    version_no = 1 if previous is None else previous.version_no + 1
    calculation = ReconciliationCalculation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=reconciliation.branch_id,
        reconciliation_id=reconciliation.id,
        version_no=version_no,
        supplier_party_id=reconciliation.supplier_party_id,
        contract_id=reconciliation.contract_id,
        purchase_order_id=reconciliation.purchase_order_id,
        currency=reconciliation.currency,
        source_fingerprint=result.source_fingerprint,
        gross_commercial_amount=result.gross_commercial_amount,
        approved_adjustment_amount=result.approved_adjustment_amount,
        proposed_payable_amount=result.proposed_payable_amount,
        source_snapshot=dict(result.source_snapshot),
        calculated_at=now,
        calculated_by_id=context.user_id,
    )
    calc_repo = ReconciliationCalculationRepository(session)
    calc_repo.add(calculation)
    session.flush()
    superseded_ids: list[uuid.UUID] = []
    if previous is not None:
        disc_repo = ReconciliationDiscrepancyRepository(session)
        for old in disc_repo.list_for_calculation(
            org_id, previous.id, status="open", limit=10000, offset=0
        ):
            old.status = "superseded"
            old.superseded_at = now
            old.superseded_by_calculation_id = calculation.id
            old.version += 1
            superseded_ids.append(old.id)
            _audit_discrepancy(
                session,
                context,
                action=PROCUREMENT_RECONCILIATION_DISCREPANCY_SUPERSEDED,
                discrepancy=old,
                metadata={
                    "previous_status": "open",
                    "resulting_status": "superseded",
                    "calculation_version": version_no,
                    "superseded_by_calculation_id": str(calculation.id),
                    "superseded_at": now.isoformat(),
                },
            )
    line_repo = ReconciliationLineRepository(session)
    line_id_map: dict[Any, uuid.UUID] = {}
    for item in result.lines:
        line_row = ReconciliationLine(
            id=uuid7(),
            organization_id=org_id,
            branch_id=reconciliation.branch_id,
            calculation_id=calculation.id,
            line_sequence=item.sequence_no,
            line_type=item.line_type,
            line_number=item.line_number,
            product_id=item.product_id,
            product_variant_id=item.product_variant_id,
            contract_line_id=item.contract_line_id,
            purchase_order_line_id=item.purchase_order_line_id,
            contracted_quantity=item.contracted_quantity,
            unit_id=item.unit_id,
            unit_code_snapshot=item.unit_code_snapshot,
            unit_factor_snapshot=item.unit_factor_snapshot,
            price_basis_quantity=item.price_basis_quantity,
            price_basis_unit_id=item.price_basis_unit_id,
            price_basis_unit_code_snapshot=item.price_basis_unit_code_snapshot,
            price_basis_unit_factor_snapshot=item.price_basis_unit_factor_snapshot,
            dimension_code=item.dimension_code,
            unit_price=item.unit_price,
            quantity_tolerance_percent=item.quantity_tolerance_percent,
            currency=item.currency,
            contracted_quantity_kg=item.contracted_quantity_kg,
            allowed_quantity_kg=item.allowed_quantity_kg,
            weighed_quantity_kg=item.weighed_quantity_kg,
            inspected_quantity_kg=item.inspected_quantity_kg,
            accepted_physical_quantity_kg=item.accepted_physical_quantity_kg,
            posted_inventory_quantity_kg=item.posted_inventory_quantity_kg,
            commercial_payable_quantity_kg=item.commercial_payable_quantity_kg,
            quality_deduction_quantity_kg=item.quality_deduction_quantity_kg,
            remaining_contractual_quantity_kg=item.remaining_contractual_quantity_kg,
            outstanding_quantity_kg=item.outstanding_quantity_kg,
            over_received_quantity_kg=item.over_received_quantity_kg,
            reversed_quantity_kg=item.reversed_quantity_kg,
            gross_commercial_amount=item.gross_commercial_amount,
            approved_adjustment_amount=item.approved_adjustment_amount,
            proposed_payable_amount=item.proposed_payable_amount,
            pricing_snapshot=dict(item.pricing_snapshot),
            adjustment_snapshot=list(item.adjustment_snapshot),
        )
        line_repo.add(line_row)
        line_id_map[item.line_id] = line_row.id
    # Dependent adjustment/discrepancy rows reference the new line IDs.
    session.flush()
    receipt_repo = ReconciliationReceiptRepository(session)
    for snap in result.receipts:
        original = receipts_by_id.get(snap.receipt_id)
        if original is None:
            raise ReconciliationCalculationInvalidError(
                "Calculated receipt evidence is missing its source record."
            )
        receipt_repo.add(
            ReconciliationReceipt(
                id=uuid7(),
                organization_id=org_id,
                branch_id=reconciliation.branch_id,
                calculation_id=calculation.id,
                receipt_id=snap.receipt_id,
                receipt_number=snap.receipt_number,
                receipt_date=snap.receipt_date,
                supplier_party_id=snap.supplier_party_id,
                product_id=snap.product_id,
                product_variant_id=snap.product_variant_id,
                contract_id=snap.contract_id,
                purchase_order_id=snap.purchase_order_id,
                purchase_order_line_id=snap.purchase_order_line_id,
                contract_line_id=snap.contract_line_id,
                gate_entry_id=original.gate_entry_id,
                weighbridge_ticket_id=original.weighbridge_ticket_id,
                quality_inspection_id=original.quality_inspection_id,
                quality_decision_id=original.quality_decision_id,
                quality_evaluation_id=original.quality_evaluation_id,
                specification_id=original.specification_id,
                weighed_quantity_kg=snap.weighed_quantity_kg,
                accepted_physical_quantity_kg=snap.accepted_physical_quantity_kg,
                posted_inventory_quantity_kg=snap.posted_inventory_quantity_kg,
                commercial_payable_quantity_kg=snap.commercial_payable_quantity_kg,
                quality_deduction_quantity_kg=snap.quality_deduction_quantity_kg,
                source_evidence_valid=snap.source_evidence_valid,
                source_snapshot=dict(snap.source_snapshot),
            )
        )
    # Dependent adjustment/discrepancy guards read receipt snapshot rows.
    session.flush()
    adjustment_repo = ReconciliationAdjustmentRepository(session)
    for item in result.adjustments:
        original = receipts_by_id.get(item.receipt_id)
        if original is None:
            continue
        evaluation_id = item.evaluation_id
        try:
            evaluation_uuid = (
                evaluation_id
                if isinstance(evaluation_id, uuid.UUID)
                else uuid.UUID(str(evaluation_id))
            )
        except (TypeError, ValueError):
            evaluation_uuid = original.quality_evaluation_id
        policy_uuid = (
            item.policy_id
            if isinstance(item.policy_id, uuid.UUID)
            else uuid.UUID(str(item.policy_id))
        )
        parameter_uuid: uuid.UUID | None = None
        if item.parameter_id is not None:
            parameter_uuid = (
                item.parameter_id
                if isinstance(item.parameter_id, uuid.UUID)
                else uuid.UUID(str(item.parameter_id))
            )
        adjustment_repo.add(
            ReconciliationAdjustment(
                id=uuid7(),
                organization_id=org_id,
                branch_id=reconciliation.branch_id,
                calculation_id=calculation.id,
                calculation_line_id=line_id_map[item.line_id],
                receipt_id=item.receipt_id,
                evaluation_id=evaluation_uuid,
                sequence_no=item.sequence_no,
                rule_key=item.rule_key,
                policy_id=policy_uuid,
                policy_code=item.policy_code,
                policy_version=item.policy_version,
                policy_type=item.policy_type,
                parameter_id=parameter_uuid,
                calculation_basis=item.calculation_basis,
                basis_quantity=item.basis_quantity,
                deduction_quantity=item.deduction_quantity,
                explanation=item.explanation or "Quality adjustment",
                affects=item.affects,
            )
        )
    disc_repo = ReconciliationDiscrepancyRepository(session)
    for draft in result.discrepancies:
        mapped_line = None if draft.line_id is None else line_id_map.get(draft.line_id)
        disc_repo.add(
            ReconciliationDiscrepancy(
                id=uuid7(),
                organization_id=org_id,
                branch_id=reconciliation.branch_id,
                reconciliation_id=reconciliation.id,
                calculation_id=calculation.id,
                calculation_line_id=mapped_line,
                source_receipt_id=draft.source_receipt_id,
                discrepancy_key=draft.discrepancy_key,
                discrepancy_type=draft.discrepancy_type,
                severity=draft.severity,
                description=draft.description,
                expected_value=draft.expected_value,
                actual_value=draft.actual_value,
                difference=draft.difference,
                value_unit=draft.value_unit,
                value_kind=draft.value_kind,
                status="open",
                version=0,
            )
        )
    return calculation, superseded_ids


def handle_calculate_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> Reconciliation:
    if not context.has(perms.RECONCILIATIONS_CALCULATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "expected_version": expected_version,
        }
    )
    repo = ReconciliationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.calculate",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    reconciliation = repo.get_for_update(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.calculate",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(reconciliation.version, expected_version)
    if reconciliation.status not in (
        RECONCILIATION_STATUS_DRAFT,
        RECONCILIATION_STATUS_CALCULATED,
    ):
        raise ReconciliationNotEditableError()
    calc_repo = ReconciliationCalculationRepository(session)
    previous = calc_repo.latest_for_reconciliation(org_id, reconciliation.id)
    result, receipts_by_id = _load_and_calculate(
        session,
        org_id,
        reconciliation,
        lock=True,
        require_posted_receipts=True,
    )
    if previous is not None and previous.source_fingerprint == result.source_fingerprint:
        return reconciliation
    previous_status = reconciliation.status
    previous_summary = (
        None if previous is None else _calculation_audit_summary(session, org_id, previous)
    )
    calculation, superseded_ids = _persist_calculation(
        session,
        context,
        reconciliation,
        result,
        receipts_by_id,
        previous=previous,
    )
    resulting_summary = _calculation_audit_summary(session, org_id, calculation)
    reconciliation.status = RECONCILIATION_STATUS_CALCULATED
    reconciliation.updated_by_id = context.user_id
    reconciliation.version += 1
    blocking = sum(1 for item in result.discrepancies if item.severity == "blocking")
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_CALCULATED,
        reconciliation=reconciliation,
        metadata={
            "previous_status": previous_status,
            "resulting_status": reconciliation.status,
            "previous_calculation": previous_summary,
            "resulting_calculation": resulting_summary,
            "calculation_id": str(calculation.id),
            "calculation_version": calculation.version_no,
            "source_fingerprint": calculation.source_fingerprint,
            "gross_commercial_amount": format(Decimal(calculation.gross_commercial_amount), "f"),
            "approved_adjustment_amount": format(
                Decimal(calculation.approved_adjustment_amount), "f"
            ),
            "proposed_payable_amount": format(Decimal(calculation.proposed_payable_amount), "f"),
            "blocking_discrepancy_count": blocking,
            "discrepancy_count": len(result.discrepancies),
            "superseded_discrepancy_ids": [str(item) for item in superseded_ids],
            "superseded_discrepancy_count": len(superseded_ids),
        },
    )
    common.idempotency_stage(
        session,
        org_id,
        "reconciliation.calculate",
        key,
        digest,
        reconciliation.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "reconciliation.calculate", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return reconciliation


# --- discrepancy resolution -------------------------------------------------


def handle_resolve_discrepancy(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    discrepancy_id: uuid.UUID,
    reason: str,
    evidence_reference: str | None = None,
    idempotency_key: str | None = None,
) -> ReconciliationDiscrepancy:
    if not context.has(perms.RECONCILIATIONS_RESOLVE_DISCREPANCY):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    cleaned_evidence = normalize_optional_text(
        evidence_reference,
        field="evidence_reference",
        max_length=_EVIDENCE_REF_MAX,
    )
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "discrepancy_id": str(discrepancy_id),
            "reason": cleaned_reason,
            "evidence_reference": cleaned_evidence,
        }
    )
    disc_repo = ReconciliationDiscrepancyRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.discrepancy.resolve",
        key=key,
        digest=digest,
        getter=lambda row_id: disc_repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    reconciliation = ReconciliationRepository(session).get_for_update(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.discrepancy.resolve",
        key=key,
        digest=digest,
        getter=lambda row_id: disc_repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    discrepancy = disc_repo.get_for_update(discrepancy_id, org_id)
    if discrepancy is None or discrepancy.reconciliation_id != reconciliation.id:
        raise ReconciliationDiscrepancyNotFoundError()
    if reconciliation.status != RECONCILIATION_STATUS_CALCULATED:
        raise DiscrepancyNotResolvableError()
    latest = ReconciliationCalculationRepository(session).latest_for_reconciliation(
        org_id, reconciliation.id
    )
    if latest is None:
        raise ReconciliationNotCalculatedError()
    if discrepancy.calculation_id != latest.id:
        raise DiscrepancyNotResolvableError()
    if discrepancy.status != "open":
        raise DiscrepancyAlreadyResolvedError()
    if requires_upstream_correction(discrepancy.discrepancy_type):
        raise DiscrepancyRequiresUpstreamCorrectionError()
    now = datetime.now(UTC)
    discrepancy.status = "resolved"
    discrepancy.resolution_reason = cleaned_reason
    discrepancy.resolution_evidence_reference = cleaned_evidence
    discrepancy.resolved_at = now
    discrepancy.resolved_by_id = context.user_id
    discrepancy.version += 1
    _audit_discrepancy(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_DISCREPANCY_RESOLVED,
        discrepancy=discrepancy,
        metadata={
            "previous_status": "open",
            "resulting_status": "resolved",
            "calculation_version": latest.version_no,
            "resolution_reason": cleaned_reason,
            "resolution_evidence_reference": cleaned_evidence,
            "resolved_by_id": str(context.user_id),
            "resolved_at": now.isoformat(),
        },
    )
    common.idempotency_stage(
        session,
        org_id,
        "reconciliation.discrepancy.resolve",
        key,
        digest,
        discrepancy.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(
                org_id, "reconciliation.discrepancy.resolve", key
            )
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = disc_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return discrepancy


# --- approve ----------------------------------------------------------------


def handle_approve_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> Reconciliation:
    if not context.has(perms.RECONCILIATIONS_APPROVE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "expected_version": expected_version,
        }
    )
    repo = ReconciliationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.approve",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    reconciliation = repo.get_for_update(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.approve",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(reconciliation.version, expected_version)
    if reconciliation.status == RECONCILIATION_STATUS_APPROVED:
        return reconciliation
    if reconciliation.status == RECONCILIATION_STATUS_DRAFT:
        raise ReconciliationNotCalculatedError()
    if reconciliation.status != RECONCILIATION_STATUS_CALCULATED:
        raise InvalidTransitionError()
    calc_repo = ReconciliationCalculationRepository(session)
    calculation = calc_repo.latest_for_reconciliation(org_id, reconciliation.id)
    if calculation is None:
        raise ReconciliationNotCalculatedError()
    try:
        current_result, _ = _load_and_calculate(
            session,
            org_id,
            reconciliation,
            lock=True,
            require_posted_receipts=False,
        )
    except (
        ReconciliationCommitmentNotEligibleError,
        ReconciliationNoPostedReceiptsError,
    ) as exc:
        raise ReconciliationStaleError() from exc
    if current_result.source_fingerprint != calculation.source_fingerprint:
        raise ReconciliationStaleError()
    disc_repo = ReconciliationDiscrepancyRepository(session)
    if disc_repo.open_blocking_count(org_id, calculation.id) > 0:
        raise UnresolvedBlockingDiscrepancyError()
    approval_summary = _calculation_audit_summary(session, org_id, calculation)
    now = datetime.now(UTC)
    reconciliation.status = RECONCILIATION_STATUS_APPROVED
    reconciliation.approved_calculation_id = calculation.id
    reconciliation.approved_at = now
    reconciliation.approved_by_id = context.user_id
    reconciliation.updated_by_id = context.user_id
    reconciliation.version += 1
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_APPROVED,
        reconciliation=reconciliation,
        metadata={
            "previous_status": RECONCILIATION_STATUS_CALCULATED,
            "resulting_status": reconciliation.status,
            "approved_calculation": approval_summary,
            "calculation_id": str(calculation.id),
            "calculation_version": calculation.version_no,
            "source_fingerprint": calculation.source_fingerprint,
            "approved_at": now.isoformat(),
            "approved_by_id": str(context.user_id),
        },
    )
    common.idempotency_stage(
        session,
        org_id,
        "reconciliation.approve",
        key,
        digest,
        reconciliation.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "reconciliation.approve", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return reconciliation


# --- cancel / supersede -----------------------------------------------------


def handle_cancel_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> Reconciliation:
    if not context.has(perms.RECONCILIATIONS_CANCEL):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "reason": cleaned_reason,
            "expected_version": expected_version,
        }
    )
    repo = ReconciliationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.cancel",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    reconciliation = repo.get_for_update(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.cancel",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(reconciliation.version, expected_version)
    if reconciliation.status == RECONCILIATION_STATUS_CANCELLED:
        return reconciliation
    if reconciliation.status not in (
        RECONCILIATION_STATUS_DRAFT,
        RECONCILIATION_STATUS_CALCULATED,
    ):
        raise ReconciliationNotEditableError()
    previous_status = reconciliation.status
    reconcile_transition(reconciliation.status, RECONCILIATION_STATUS_CANCELLED)
    now = datetime.now(UTC)
    reconciliation.status = RECONCILIATION_STATUS_CANCELLED
    reconciliation.cancelled_at = now
    reconciliation.cancelled_by_id = context.user_id
    reconciliation.cancel_reason = cleaned_reason
    reconciliation.updated_by_id = context.user_id
    reconciliation.version += 1
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_CANCELLED,
        reconciliation=reconciliation,
        metadata={
            "previous_status": previous_status,
            "resulting_status": reconciliation.status,
            "reason": cleaned_reason,
        },
    )
    common.idempotency_stage(
        session,
        org_id,
        "reconciliation.cancel",
        key,
        digest,
        reconciliation.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "reconciliation.cancel", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return reconciliation


def handle_supersede_reconciliation(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> Reconciliation:
    if not context.has(perms.RECONCILIATIONS_SUPERSEDE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "reason": cleaned_reason,
            "expected_version": expected_version,
        }
    )
    repo = ReconciliationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.supersede",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    old = repo.get_for_update(reconciliation_id, org_id)
    if old is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="reconciliation.supersede",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(old.version, expected_version)
    if old.status != RECONCILIATION_STATUS_APPROVED:
        raise ReconciliationSupersedeNotAllowedError()
    reconcile_transition(old.status, RECONCILIATION_STATUS_SUPERSEDED)
    now = datetime.now(UTC)
    business_date = now.date()
    period_key = str(business_date.year)
    sequence = DocumentSequenceRepository(session).next_number(org_id, "reconciliation", period_key)
    new_id = uuid7()
    new = Reconciliation(
        id=new_id,
        organization_id=org_id,
        branch_id=old.branch_id,
        reconciliation_number=common.document_number("reconciliation", period_key, sequence),
        scope_type=old.scope_type,
        supplier_party_id=old.supplier_party_id,
        contract_id=old.contract_id,
        purchase_order_id=old.purchase_order_id,
        currency=old.currency,
        status=RECONCILIATION_STATUS_DRAFT,
        reconciliation_date=business_date,
        notes=old.notes,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(new)
    # Live-draft uniqueness ignores approved rows; insert the new draft first so
    # the old row can then move to superseded with a valid self-FK.
    session.flush()
    old.status = RECONCILIATION_STATUS_SUPERSEDED
    old.superseded_at = now
    old.superseded_by_id = context.user_id
    old.supersede_reason = cleaned_reason
    old.superseded_by_reconciliation_id = new_id
    old.updated_by_id = context.user_id
    old.version += 1
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_SUPERSEDED,
        reconciliation=old,
        metadata={
            "previous_status": RECONCILIATION_STATUS_APPROVED,
            "resulting_status": old.status,
            "reason": cleaned_reason,
            "superseded_by_reconciliation_id": str(new.id),
        },
    )
    _audit_reconciliation(
        session,
        context,
        action=PROCUREMENT_RECONCILIATION_CREATED,
        reconciliation=new,
        metadata={
            "previous_status": None,
            "resulting_status": new.status,
            "supersedes_reconciliation_id": str(old.id),
        },
    )
    common.idempotency_stage(session, org_id, "reconciliation.supersede", key, digest, new.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "reconciliation.supersede", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return new


# --- settlement preparation -------------------------------------------------


def _snapshot_decimal(value: Decimal | None) -> str | None:
    return None if value is None else format(Decimal(value), "f")


def _supporting_snapshot(
    session: SASession,
    reconciliation: Reconciliation,
    calculation: ReconciliationCalculation,
) -> dict[str, Any]:
    org_id = reconciliation.organization_id
    lines = ReconciliationLineRepository(session).list_for_calculation(org_id, calculation.id)
    receipts = ReconciliationReceiptRepository(session).list_for_calculation(org_id, calculation.id)
    adjustments = ReconciliationAdjustmentRepository(session).list_for_calculation(
        org_id, calculation.id
    )
    discrepancies = ReconciliationDiscrepancyRepository(session).list_for_calculation(
        org_id, calculation.id, status="open", limit=10000, offset=0
    )
    return {
        "reconciliation_id": str(reconciliation.id),
        "reconciliation_number": reconciliation.reconciliation_number,
        "calculation_id": str(calculation.id),
        "calculation_version": calculation.version_no,
        "source_fingerprint": calculation.source_fingerprint,
        "scope_type": reconciliation.scope_type,
        "branch_id": str(reconciliation.branch_id),
        "supplier_party_id": str(reconciliation.supplier_party_id),
        "contract_id": None
        if reconciliation.contract_id is None
        else str(reconciliation.contract_id),
        "purchase_order_id": None
        if reconciliation.purchase_order_id is None
        else str(reconciliation.purchase_order_id),
        "currency": calculation.currency,
        "gross_commercial_amount": _snapshot_decimal(calculation.gross_commercial_amount),
        "approved_adjustment_amount": _snapshot_decimal(calculation.approved_adjustment_amount),
        "proposed_payable_amount": _snapshot_decimal(calculation.proposed_payable_amount),
        "approval": {
            "approved_at": None
            if reconciliation.approved_at is None
            else reconciliation.approved_at.isoformat(),
            "approved_by_id": None
            if reconciliation.approved_by_id is None
            else str(reconciliation.approved_by_id),
            "approved_calculation_id": None
            if reconciliation.approved_calculation_id is None
            else str(reconciliation.approved_calculation_id),
        },
        "lines": [
            {
                "id": str(line.id),
                "line_sequence": line.line_sequence,
                "line_type": line.line_type,
                "line_number": line.line_number,
                "product_id": str(line.product_id),
                "product_variant_id": None
                if line.product_variant_id is None
                else str(line.product_variant_id),
                "contract_line_id": None
                if line.contract_line_id is None
                else str(line.contract_line_id),
                "purchase_order_line_id": None
                if line.purchase_order_line_id is None
                else str(line.purchase_order_line_id),
                "contracted_quantity_kg": _snapshot_decimal(line.contracted_quantity_kg),
                "allowed_quantity_kg": _snapshot_decimal(line.allowed_quantity_kg),
                "weighed_quantity_kg": _snapshot_decimal(line.weighed_quantity_kg),
                "inspected_quantity_kg": _snapshot_decimal(line.inspected_quantity_kg),
                "accepted_physical_quantity_kg": _snapshot_decimal(
                    line.accepted_physical_quantity_kg
                ),
                "posted_inventory_quantity_kg": _snapshot_decimal(
                    line.posted_inventory_quantity_kg
                ),
                "commercial_payable_quantity_kg": _snapshot_decimal(
                    line.commercial_payable_quantity_kg
                ),
                "quality_deduction_quantity_kg": _snapshot_decimal(
                    line.quality_deduction_quantity_kg
                ),
                "remaining_contractual_quantity_kg": _snapshot_decimal(
                    line.remaining_contractual_quantity_kg
                ),
                "outstanding_quantity_kg": _snapshot_decimal(line.outstanding_quantity_kg),
                "over_received_quantity_kg": _snapshot_decimal(line.over_received_quantity_kg),
                "reversed_quantity_kg": _snapshot_decimal(line.reversed_quantity_kg),
                "currency": line.currency,
                "unit_price": _snapshot_decimal(line.unit_price),
                "price_basis_quantity": _snapshot_decimal(line.price_basis_quantity),
                "price_basis_unit_code_snapshot": line.price_basis_unit_code_snapshot,
                "price_basis_unit_factor_snapshot": _snapshot_decimal(
                    line.price_basis_unit_factor_snapshot
                ),
                "gross_commercial_amount": _snapshot_decimal(line.gross_commercial_amount),
                "approved_adjustment_amount": _snapshot_decimal(line.approved_adjustment_amount),
                "proposed_payable_amount": _snapshot_decimal(line.proposed_payable_amount),
                "pricing_snapshot": dict(line.pricing_snapshot),
                "adjustment_snapshot": list(line.adjustment_snapshot),
            }
            for line in lines
        ],
        "receipts": [
            {
                "id": str(receipt.id),
                "receipt_id": str(receipt.receipt_id),
                "receipt_number": receipt.receipt_number,
                "receipt_date": receipt.receipt_date.isoformat(),
                "gate_entry_id": str(receipt.gate_entry_id),
                "weighbridge_ticket_id": str(receipt.weighbridge_ticket_id),
                "quality_inspection_id": str(receipt.quality_inspection_id),
                "quality_decision_id": str(receipt.quality_decision_id),
                "quality_evaluation_id": str(receipt.quality_evaluation_id),
                "specification_id": str(receipt.specification_id),
                "weighed_quantity_kg": _snapshot_decimal(receipt.weighed_quantity_kg),
                "accepted_physical_quantity_kg": _snapshot_decimal(
                    receipt.accepted_physical_quantity_kg
                ),
                "posted_inventory_quantity_kg": _snapshot_decimal(
                    receipt.posted_inventory_quantity_kg
                ),
                "commercial_payable_quantity_kg": _snapshot_decimal(
                    receipt.commercial_payable_quantity_kg
                ),
                "quality_deduction_quantity_kg": _snapshot_decimal(
                    receipt.quality_deduction_quantity_kg
                ),
                "source_evidence_valid": receipt.source_evidence_valid,
            }
            for receipt in receipts
        ],
        "approved_adjustments": [
            {
                "id": str(item.id),
                "calculation_line_id": str(item.calculation_line_id),
                "receipt_id": str(item.receipt_id),
                "evaluation_id": str(item.evaluation_id),
                "sequence_no": item.sequence_no,
                "rule_key": item.rule_key,
                "policy_id": str(item.policy_id),
                "policy_code": item.policy_code,
                "policy_version": item.policy_version,
                "policy_type": item.policy_type,
                "calculation_basis": item.calculation_basis,
                "basis_quantity": _snapshot_decimal(item.basis_quantity),
                "deduction_quantity": _snapshot_decimal(item.deduction_quantity),
                "explanation": item.explanation,
                "affects": item.affects,
            }
            for item in adjustments
        ],
        "outstanding_discrepancies": [
            {
                "id": str(item.id),
                "discrepancy_key": item.discrepancy_key,
                "discrepancy_type": item.discrepancy_type,
                "severity": item.severity,
                "status": item.status,
                "description": item.description,
                "expected_value": item.expected_value,
                "actual_value": item.actual_value,
                "difference": item.difference,
                "value_unit": item.value_unit,
                "value_kind": item.value_kind,
            }
            for item in discrepancies
        ],
    }


def handle_prepare_settlement(
    session: SASession,
    context: AuthorizationContext,
    *,
    reconciliation_id: uuid.UUID,
    notes: str | None = None,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> SettlementPreparation:
    if not context.has(perms.SETTLEMENT_PREPARATIONS_PREPARE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_notes = normalize_optional_text(notes, field="notes", max_length=_UPDATABLE_NOTES_MAX)
    digest = common.request_hash(
        {
            "reconciliation_id": str(reconciliation_id),
            "notes": cleaned_notes,
            "expected_version": expected_version,
        }
    )
    prep_repo = SettlementPreparationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="settlement_preparation.prepare",
        key=key,
        digest=digest,
        getter=lambda row_id: prep_repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    reconciliation = ReconciliationRepository(session).get_for_update(reconciliation_id, org_id)
    if reconciliation is None:
        raise ReconciliationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="settlement_preparation.prepare",
        key=key,
        digest=digest,
        getter=lambda row_id: prep_repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(reconciliation.version, expected_version)
    if (
        reconciliation.status != RECONCILIATION_STATUS_APPROVED
        or reconciliation.approved_calculation_id is None
    ):
        raise SettlementReconciliationNotApprovedError()
    calc_repo = ReconciliationCalculationRepository(session)
    calculation = calc_repo.get_in_org(reconciliation.approved_calculation_id, org_id)
    if calculation is None or calculation.reconciliation_id != reconciliation.id:
        raise SettlementReconciliationNotApprovedError()
    if ReconciliationDiscrepancyRepository(session).open_blocking_count(org_id, calculation.id) > 0:
        raise UnresolvedBlockingDiscrepancyError()
    # Serialize settlement obligations for one commitment scope.
    scope_key = (
        f"procurement.settlement_scope:{reconciliation.scope_type}:"
        f"{reconciliation.purchase_order_id or reconciliation.contract_id}"
    )
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key)::bigint)"),
        {"key": scope_key},
    )
    if prep_repo.active_for_reconciliation(
        org_id, reconciliation.id
    ) is not None or prep_repo.active_for_scope(
        org_id,
        scope_type=reconciliation.scope_type,
        contract_id=reconciliation.contract_id,
        purchase_order_id=reconciliation.purchase_order_id,
    ):
        raise DuplicateSettlementPreparationError()
    if reconciliation.approved_at is None or reconciliation.approved_by_id is None:
        raise SettlementReconciliationNotApprovedError()
    now = datetime.now(UTC)
    period_key = str(now.year)
    sequence = DocumentSequenceRepository(session).next_number(
        org_id, "settlement_preparation", period_key
    )
    preparation = SettlementPreparation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=reconciliation.branch_id,
        preparation_number=common.document_number("settlement_preparation", period_key, sequence),
        reconciliation_id=reconciliation.id,
        calculation_id=calculation.id,
        supplier_party_id=reconciliation.supplier_party_id,
        contract_id=reconciliation.contract_id,
        purchase_order_id=reconciliation.purchase_order_id,
        currency=reconciliation.currency,
        status=SETTLEMENT_STATUS_PREPARED,
        gross_commercial_amount=Decimal(calculation.gross_commercial_amount),
        approved_adjustment_amount=Decimal(calculation.approved_adjustment_amount),
        proposed_payable_amount=Decimal(calculation.proposed_payable_amount),
        approved_at=reconciliation.approved_at,
        approved_by_id=reconciliation.approved_by_id,
        supporting_snapshot=_supporting_snapshot(session, reconciliation, calculation),
        notes=cleaned_notes,
        prepared_at=now,
        prepared_by_id=context.user_id,
        version=0,
    )
    prep_repo.add(preparation)
    common.idempotency_stage(
        session,
        org_id,
        "settlement_preparation.prepare",
        key,
        digest,
        preparation.id,
    )
    _audit_settlement(
        session,
        context,
        action=PROCUREMENT_SETTLEMENT_PREPARATION_PREPARED,
        preparation=preparation,
        metadata={
            "reconciliation_number": reconciliation.reconciliation_number,
            "reconciliation_status": reconciliation.status,
            "previous_status": None,
            "resulting_status": preparation.status,
            "calculation_version": calculation.version_no,
            "source_fingerprint": calculation.source_fingerprint,
            "approved_calculation": _calculation_audit_summary(session, org_id, calculation),
            "approved_at": None
            if preparation.approved_at is None
            else preparation.approved_at.isoformat(),
            "approved_by_id": None
            if preparation.approved_by_id is None
            else str(preparation.approved_by_id),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(
                org_id, "settlement_preparation.prepare", key
            )
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = prep_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return preparation


def handle_cancel_settlement(
    session: SASession,
    context: AuthorizationContext,
    *,
    preparation_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> SettlementPreparation:
    if not context.has(perms.SETTLEMENT_PREPARATIONS_CANCEL):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "preparation_id": str(preparation_id),
            "reason": cleaned_reason,
            "expected_version": expected_version,
        }
    )
    repo = SettlementPreparationRepository(session)
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="settlement_preparation.cancel",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    preparation = repo.get_for_update(preparation_id, org_id)
    if preparation is None:
        raise SettlementPreparationNotFoundError()
    existing = _idempotent_row(
        session,
        org_id=org_id,
        operation="settlement_preparation.cancel",
        key=key,
        digest=digest,
        getter=lambda row_id: repo.get_in_org(row_id, org_id),
    )
    if existing is not None:
        return existing
    common.check_expected_version(preparation.version, expected_version)
    if preparation.status == SETTLEMENT_STATUS_CANCELLED:
        return preparation
    if preparation.status != SETTLEMENT_STATUS_PREPARED:
        raise SettlementPreparationNotCancellableError()
    settlement_transition(preparation.status, SETTLEMENT_STATUS_CANCELLED)
    now = datetime.now(UTC)
    preparation.status = SETTLEMENT_STATUS_CANCELLED
    preparation.cancelled_at = now
    preparation.cancelled_by_id = context.user_id
    preparation.cancel_reason = cleaned_reason
    preparation.version += 1
    _audit_settlement(
        session,
        context,
        action=PROCUREMENT_SETTLEMENT_PREPARATION_CANCELLED,
        preparation=preparation,
        metadata={
            "previous_status": SETTLEMENT_STATUS_PREPARED,
            "resulting_status": preparation.status,
            "reason": cleaned_reason,
        },
    )
    common.idempotency_stage(
        session,
        org_id,
        "settlement_preparation.cancel",
        key,
        digest,
        preparation.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(
                org_id, "settlement_preparation.cancel", key
            )
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
    return preparation
