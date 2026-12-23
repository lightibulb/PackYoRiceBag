"""Purchase receipt command handlers (P3.4).

One handler = one transaction (P0.1 rule 22). Receipt posting and reversal call
the inventory facade inside this transaction; inventory never commits. Lock
order: receipt (when existing) -> gate entry -> weighbridge ticket -> quality
inspection -> quality decision -> purchase order -> contract allocation
advisory -> contract -> inventory balance. Upstream eligibility is revalidated
under locks before posting; drafts never reserve procurement quantity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.inventory import (
    InventoryLotConflictError,
    InventoryQuantityUnavailableError,
    receive_purchase_lot,
    reverse_purchase_lot,
)
from pyrb.modules.org import get_location, get_warehouse
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common, quality_common
from pyrb.modules.procurement.domain.errors import (
    GateEntryNotFoundError,
    IdempotencyConflictError,
    ProcurementInvalidError,
    PurchaseReceiptInvalidError,
    PurchaseReceiptNotFoundError,
    QualityInspectionNotFoundError,
    ReceiptCommitmentNotEligibleError,
    ReceiptCommitmentRequiredError,
    ReceiptDuplicateError,
    ReceiptLineAmbiguousError,
    ReceiptLocationInvalidError,
    ReceiptNotDraftError,
    ReceiptNotPostedError,
    ReceiptQualityNotEligibleError,
    ReceiptReversalNotAllowedError,
    ReceiptSourceNotEligibleError,
    ReceiptUnitIncompatibleError,
    ReceiptWarehouseInvalidError,
    WeighbridgeTicketNotFoundError,
)
from pyrb.modules.procurement.domain.receipt_rules import (
    RECEIPT_STATUS_CANCELLED,
    RECEIPT_STATUS_DRAFT,
    RECEIPT_STATUS_POSTED,
    RECEIPT_STATUS_REVERSED,
    allowed_commitment_kg,
    assert_receipt_transition,
    assert_receipt_within_remaining,
    validate_receipt_date,
)
from pyrb.modules.procurement.domain.rules import (
    CONSUMING_PO_STATUSES,
    CONTRACT_STATUS_APPROVED,
    normalize_optional_text,
    normalize_required_text,
)
from pyrb.modules.procurement.domain.weighbridge_rules import (
    GATE_ENTRY_STATUS_DEPARTED,
    GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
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
    QualitySpecification,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    QualityDecisionRepository,
    QualityEvaluationDeductionRepository,
    QualityEvaluationRepository,
    QualityInspectionRepository,
    QualitySpecificationRepository,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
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
    PROCUREMENT_PURCHASE_RECEIPT_CANCELLED,
    PROCUREMENT_PURCHASE_RECEIPT_CREATED,
    PROCUREMENT_PURCHASE_RECEIPT_POSTED,
    PROCUREMENT_PURCHASE_RECEIPT_REVERSED,
    PROCUREMENT_PURCHASE_RECEIPT_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"
_RECEIPT_NUMBER_UQ = "uq_purchase_receipt_org_number"
_RECEIPT_GATE_INDEX = "uq_purchase_receipt_active_gate"
_RECEIPT_TICKET_INDEX = "uq_purchase_receipt_active_ticket"
_RECEIPT_DECISION_INDEX = "uq_purchase_receipt_active_decision"
_LOT_ORIGIN_UQ = "uq_lot_origin"
_LOT_CODE_UQ = "uq_lot_org_code"
_TXN_SOURCE_UQ = "uq_stock_transaction_source"
_MOVEMENT_SOURCE_UQ = "uq_stock_movement_source_kind"
_BALANCE_KEY_UQ = "uq_stock_balance_key"
_QUALITY_ELIGIBLE_OUTCOMES = frozenset({"accepted", "conditionally_accepted"})
_ALLOWED_RECEIPT_PURPOSES = frozenset({"receiving", "storage", "staging", "other"})
_LEAF_LOCATION_TYPES = frozenset({"bin", "floor_location"})
_UPDATABLE_DRAFT_FIELDS = frozenset({"warehouse_id", "location_id", "receipt_date", "notes"})


@dataclass
class _ResolvedReceipt:
    gate: GateEntry
    ticket: WeighbridgeTicket
    inspection: QualityInspection
    decision: QualityDecision
    evaluation: QualityEvaluation
    specification: QualitySpecification
    contract: Contract | None
    purchase_order: PurchaseOrder | None
    purchase_order_line: PurchaseOrderLine | None
    contract_line: ContractLine | None
    supplier_party_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    physical_quantity: Decimal
    quality_adjusted_quantity: Decimal
    quality_snapshot: dict[str, Any]


def _receipt_resource(receipt_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_purchase_receipt", id=str(receipt_id))


def _audit_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    receipt: PurchaseReceipt,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "receipt_number": receipt.receipt_number,
        "status": receipt.status,
        "branch_id": str(receipt.branch_id),
        "receipt_date": receipt.receipt_date.isoformat(),
        "physical_quantity": format(Decimal(receipt.physical_quantity), "f"),
        "inventory_quantity": format(Decimal(receipt.inventory_quantity), "f"),
        "quality_adjusted_quantity": format(Decimal(receipt.quality_adjusted_quantity), "f"),
        "unit_code": receipt.unit_code,
        "gate_entry_id": str(receipt.gate_entry_id),
        "weighbridge_ticket_id": str(receipt.weighbridge_ticket_id),
        "quality_inspection_id": str(receipt.quality_inspection_id),
        "quality_decision_id": str(receipt.quality_decision_id),
    }
    if receipt.contract_id is not None:
        payload["contract_id"] = str(receipt.contract_id)
    if receipt.purchase_order_id is not None:
        payload["purchase_order_id"] = str(receipt.purchase_order_id)
    if receipt.purchase_order_line_id is not None:
        payload["purchase_order_line_id"] = str(receipt.purchase_order_line_id)
    if receipt.contract_line_id is not None:
        payload["contract_line_id"] = str(receipt.contract_line_id)
    if receipt.lot_id is not None:
        payload["lot_id"] = str(receipt.lot_id)
    if receipt.inventory_transaction_id is not None:
        payload["inventory_transaction_id"] = str(receipt.inventory_transaction_id)
    if receipt.inventory_movement_id is not None:
        payload["inventory_movement_id"] = str(receipt.inventory_movement_id)
    if receipt.reversal_transaction_id is not None:
        payload["reversal_transaction_id"] = str(receipt.reversal_transaction_id)
    if receipt.reversal_movement_id is not None:
        payload["reversal_movement_id"] = str(receipt.reversal_movement_id)
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=receipt.organization_id,
            branch_id=receipt.branch_id,
            resource=_receipt_resource(receipt.id),
            metadata=payload,
        )
    )


def _line_matches_product(
    line: Any,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
) -> bool:
    if line.product_id != product_id:
        return False
    return not (
        product_variant_id is not None
        and line.product_variant_id is not None
        and product_variant_id != line.product_variant_id
    )


def _validate_destination(
    session: SASession,
    *,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    location_id: uuid.UUID,
) -> None:
    warehouse = get_warehouse(session, warehouse_id, org_id)
    if warehouse is None or warehouse.status != "active" or warehouse.branch_id != branch_id:
        raise ReceiptWarehouseInvalidError()
    location = get_location(session, location_id, org_id)
    if (
        location is None
        or location.effective_status != "active"
        or location.warehouse_id != warehouse_id
        or location.location_type not in _LEAF_LOCATION_TYPES
        or location.purpose not in _ALLOWED_RECEIPT_PURPOSES
    ):
        raise ReceiptLocationInvalidError()


def _decimal_text(value: Any) -> str | None:
    if value is None:
        return None
    return format(Decimal(value), "f")


def _build_quality_snapshot(
    session: SASession,
    *,
    org_id: uuid.UUID,
    gate: GateEntry,
    ticket: WeighbridgeTicket,
    inspection: QualityInspection,
    decision: QualityDecision,
    evaluation: QualityEvaluation,
    specification: QualitySpecification,
) -> dict[str, Any]:
    lines = QualityEvaluationDeductionRepository(session).list_for_evaluation(evaluation.id, org_id)
    return {
        "gate_entry_id": str(gate.id),
        "gate_entry_number": gate.gate_entry_number,
        "weighbridge_ticket_id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "inspection_id": str(inspection.id),
        "inspection_number": inspection.inspection_number,
        "decision_id": str(decision.id),
        "outcome": decision.outcome,
        "calculated_recommendation": decision.calculated_recommendation,
        "decision_reason": decision.reason,
        "is_override": decision.is_override,
        "override_reason": decision.override_reason,
        "override_authorized_by_id": None
        if decision.override_authorized_by_id is None
        else str(decision.override_authorized_by_id),
        "override_authorized_at": None
        if decision.override_authorized_at is None
        else decision.override_authorized_at.isoformat(),
        "decided_at": decision.decided_at.isoformat(),
        "decided_by_id": str(decision.decided_by_id),
        "evaluation_id": str(evaluation.id),
        "evaluation_sequence_no": evaluation.sequence_no,
        "specification_id": str(specification.id),
        "specification_code": specification.code,
        "specification_version": specification.spec_version,
        "calculation_version": evaluation.calculation_version,
        "physical_net_load": _decimal_text(evaluation.physical_net_load),
        "physical_net_load_unit_code": evaluation.physical_net_load_unit_code,
        "total_deduction": _decimal_text(evaluation.total_deduction),
        "quality_adjusted_quantity": _decimal_text(evaluation.quality_adjusted_quantity),
        "recommendation": evaluation.recommendation,
        "mandatory_rejection": bool(evaluation.mandatory_rejection),
        "warnings": list(evaluation.warnings),
        "deduction_lines": [
            {
                "sequence_no": line.sequence_no,
                "rule_key": line.rule_key,
                "policy_id": str(line.policy_id),
                "policy_code": line.policy_code,
                "policy_version": line.policy_version,
                "policy_type": line.policy_type,
                "parameter_id": None if line.parameter_id is None else str(line.parameter_id),
                "calculation_basis": line.calculation_basis,
                "basis_quantity": _decimal_text(line.basis_quantity),
                "unrounded_amount": line.unrounded_amount,
                "deduction_amount": _decimal_text(line.deduction_amount),
                "explanation": line.explanation,
                "affects": line.affects,
            }
            for line in lines
        ],
    }


def _validate_quality_and_ticket(
    session: SASession,
    *,
    org_id: uuid.UUID,
    gate: GateEntry,
    ticket: WeighbridgeTicket,
    inspection: QualityInspection,
    decision: QualityDecision | None,
) -> tuple[QualityDecision, QualityEvaluation, QualitySpecification]:
    quality_common.assert_ticket_eligible(session, org_id=org_id, ticket=ticket, gate=gate)
    if gate.status not in (
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
        GATE_ENTRY_STATUS_DEPARTED,
    ):
        raise ReceiptSourceNotEligibleError()
    if inspection.status != "finalized":
        raise ReceiptQualityNotEligibleError()
    if decision is None:
        raise ReceiptQualityNotEligibleError()
    if (
        not decision.is_authoritative
        or decision.superseded_at is not None
        or decision.inspection_id != inspection.id
        or decision.weighbridge_ticket_id != ticket.id
        or decision.outcome not in _QUALITY_ELIGIBLE_OUTCOMES
    ):
        raise ReceiptQualityNotEligibleError()
    if decision.outcome == "conditionally_accepted" and (
        decision.override_authorized_by_id is None
        or decision.override_authorized_at is None
        or (decision.reason is None and decision.override_reason is None)
    ):
        raise ReceiptQualityNotEligibleError()
    if inspection.current_evaluation_id != decision.evaluation_id:
        raise ReceiptQualityNotEligibleError()
    evaluation = QualityEvaluationRepository(session).get_in_inspection(
        decision.evaluation_id, inspection.id, org_id
    )
    if evaluation is None:
        raise ReceiptQualityNotEligibleError()
    if (
        evaluation.inspection_id != inspection.id
        or evaluation.specification_id != inspection.specification_id
        or evaluation.physical_net_load_unit_code != "KG"
        or Decimal(evaluation.physical_net_load) != Decimal(ticket.net_load_weight or 0)
        or Decimal(evaluation.quality_adjusted_quantity) < 0
        or Decimal(evaluation.quality_adjusted_quantity) > Decimal(evaluation.physical_net_load)
    ):
        raise ReceiptQualityNotEligibleError()
    specification = QualitySpecificationRepository(session).get_in_org(
        inspection.specification_id, org_id
    )
    if specification is None:
        raise ReceiptQualityNotEligibleError()
    return decision, evaluation, specification


def _resolve_commitment(
    session: SASession,
    *,
    org_id: uuid.UUID,
    context: AuthorizationContext,
    gate: GateEntry,
    ticket: WeighbridgeTicket,
    inspection: QualityInspection,
    receipt_date: date,
    lock: bool,
) -> tuple[
    Contract | None,
    PurchaseOrder | None,
    PurchaseOrderLine | None,
    ContractLine | None,
    uuid.UUID | None,
    uuid.UUID | None,
]:
    product_id = inspection.product_id
    if product_id is None:
        raise ReceiptSourceNotEligibleError()
    product_variant_id = inspection.product_variant_id
    if inspection.supplier_party_id is None:
        raise ReceiptSourceNotEligibleError()
    if gate.supplier_party_id != inspection.supplier_party_id:
        raise ReceiptSourceNotEligibleError()
    if gate.expected_product_id is not None and (
        gate.expected_product_id != product_id
        or (
            gate.expected_product_variant_id is not None
            and gate.expected_product_variant_id != product_variant_id
        )
    ):
        raise ReceiptSourceNotEligibleError()
    if (
        gate.contract_id != inspection.contract_id
        or gate.purchase_order_id != inspection.purchase_order_id
        or gate.purchase_order_line_id != inspection.purchase_order_line_id
    ):
        raise ReceiptSourceNotEligibleError()
    if inspection.contract_id is None and inspection.purchase_order_id is None:
        raise ReceiptCommitmentRequiredError()

    po: PurchaseOrder | None = None
    if inspection.purchase_order_id is not None:
        po_repo = PurchaseOrderRepository(session)
        po = (
            po_repo.get_for_update(inspection.purchase_order_id, org_id)
            if lock
            else po_repo.get_in_org(inspection.purchase_order_id, org_id)
        )
        if po is None or po.branch_id != ticket.branch_id:
            raise ReceiptCommitmentNotEligibleError()
        if po.supplier_party_id != inspection.supplier_party_id:
            raise ReceiptCommitmentNotEligibleError()
        if po.status not in CONSUMING_PO_STATUSES:
            raise ReceiptCommitmentNotEligibleError()

    contract_id = inspection.contract_id
    if po is not None and po.contract_id is not None:
        if contract_id is not None and contract_id != po.contract_id:
            raise ReceiptCommitmentNotEligibleError()
        contract_id = po.contract_id
    contract: Contract | None = None
    if contract_id is not None:
        if lock:
            lock_contract_allocation(session, contract_id)
        contract_repo = ContractRepository(session)
        contract = (
            contract_repo.get_for_update(contract_id, org_id)
            if lock
            else contract_repo.get_in_org(contract_id, org_id)
        )
        if contract is None or contract.branch_id != ticket.branch_id:
            raise ReceiptCommitmentNotEligibleError()
        if contract.supplier_party_id != inspection.supplier_party_id:
            raise ReceiptCommitmentNotEligibleError()
        if contract.status != CONTRACT_STATUS_APPROVED:
            raise ReceiptCommitmentNotEligibleError()
        if receipt_date < contract.effective_date or receipt_date > contract.expiry_date:
            raise ReceiptCommitmentNotEligibleError()

    po_line: PurchaseOrderLine | None = None
    if inspection.purchase_order_line_id is not None:
        if po is None:
            raise ReceiptCommitmentNotEligibleError()
        po_line = PurchaseOrderLineRepository(session).get_in_order(
            inspection.purchase_order_line_id, po.id, org_id
        )
        if po_line is None or not _line_matches_product(po_line, product_id, product_variant_id):
            raise ReceiptCommitmentNotEligibleError()
    elif po is not None:
        po_matches = [
            line
            for line in PurchaseOrderLineRepository(session).list_for_order(po.id, org_id)
            if _line_matches_product(line, product_id, product_variant_id)
        ]
        if not po_matches:
            raise ReceiptCommitmentNotEligibleError()
        if len(po_matches) > 1:
            raise ReceiptLineAmbiguousError()
        po_line = po_matches[0]

    contract_line: ContractLine | None = None
    if contract is not None:
        if po_line is not None and po_line.contract_line_id is not None:
            contract_line = ContractLineRepository(session).get_in_contract(
                po_line.contract_line_id, contract.id, org_id
            )
            if contract_line is None or not _line_matches_product(
                contract_line, product_id, product_variant_id
            ):
                raise ReceiptCommitmentNotEligibleError()
        else:
            matches = [
                line
                for line in ContractLineRepository(session).list_for_contract(contract.id, org_id)
                if _line_matches_product(line, product_id, product_variant_id)
            ]
            if not matches:
                raise ReceiptCommitmentNotEligibleError()
            if len(matches) > 1:
                raise ReceiptLineAmbiguousError()
            contract_line = matches[0]
    if po_line is None and contract_line is None:
        raise ReceiptCommitmentNotEligibleError()
    if po_line is not None and po_line.dimension_code != "mass":
        raise ReceiptUnitIncompatibleError()
    if contract_line is not None and contract_line.dimension_code != "mass":
        raise ReceiptUnitIncompatibleError()
    return (
        contract,
        po,
        po_line,
        contract_line,
        contract_id,
        None if po is None else po.id,
    )


def _assert_quantity_available(
    session: SASession,
    *,
    org_id: uuid.UUID,
    physical_quantity: Decimal,
    po_line: PurchaseOrderLine | None,
    contract_line: ContractLine | None,
) -> None:
    receipt_repo = PurchaseReceiptRepository(session)
    if po_line is not None:
        allowed_po = allowed_commitment_kg(po_line.ordered_quantity, po_line.unit_factor_snapshot)
        received_po = receipt_repo.received_kg_by_po_lines(org_id, [po_line.id]).get(
            po_line.id, Decimal("0")
        )
        assert_receipt_within_remaining(physical_quantity, allowed_po, received_po)
    if contract_line is not None:
        allowed_contract = allowed_commitment_kg(
            contract_line.contracted_quantity,
            contract_line.unit_factor_snapshot,
            tolerance_percent=contract_line.quantity_tolerance_percent,
        )
        received_contract = receipt_repo.received_kg_by_contract_lines(
            org_id, [contract_line.id]
        ).get(contract_line.id, Decimal("0"))
        assert_receipt_within_remaining(physical_quantity, allowed_contract, received_contract)


def _resolve_eligible_source(
    session: SASession,
    *,
    context: AuthorizationContext,
    org_id: uuid.UUID,
    inspection_id: uuid.UUID,
    receipt_date: date,
    warehouse_id: uuid.UUID,
    location_id: uuid.UUID,
    lock: bool,
    check_quantity: bool,
) -> _ResolvedReceipt:
    inspection_repo = QualityInspectionRepository(session)
    inspection = inspection_repo.get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    if lock:
        ticket, gate = quality_common.lock_quality_ticket(
            session, context, inspection.weighbridge_ticket_id
        )
        locked = inspection_repo.get_for_update(inspection_id, org_id)
        if locked is None:
            raise QualityInspectionNotFoundError()
        inspection = locked
    else:
        ticket_repo = WeighbridgeTicketRepository(session)
        ticket_row = ticket_repo.get_in_org(inspection.weighbridge_ticket_id, org_id)
        if ticket_row is None:
            raise WeighbridgeTicketNotFoundError()
        ticket = ticket_row
        gate_row = GateEntryRepository(session).get_in_org(inspection.gate_entry_id, org_id)
        if gate_row is None:
            raise GateEntryNotFoundError()
        gate = gate_row
    if (
        inspection.organization_id != org_id
        or inspection.gate_entry_id != gate.id
        or inspection.weighbridge_ticket_id != ticket.id
        or inspection.branch_id != ticket.branch_id
        or ticket.gate_entry_id != gate.id
    ):
        raise ReceiptSourceNotEligibleError()
    decision = (
        QualityDecisionRepository(session).get_for_update(inspection.id, org_id)
        if lock
        else QualityDecisionRepository(session).get_for_inspection(inspection.id, org_id)
    )
    decision, evaluation, specification = _validate_quality_and_ticket(
        session,
        org_id=org_id,
        gate=gate,
        ticket=ticket,
        inspection=inspection,
        decision=decision,
    )
    _validate_destination(
        session,
        org_id=org_id,
        branch_id=ticket.branch_id,
        warehouse_id=warehouse_id,
        location_id=location_id,
    )
    (
        contract,
        po,
        po_line,
        contract_line,
        contract_id,
        po_id,
    ) = _resolve_commitment(
        session,
        org_id=org_id,
        context=context,
        gate=gate,
        ticket=ticket,
        inspection=inspection,
        receipt_date=receipt_date,
        lock=lock,
    )
    physical_quantity = Decimal(ticket.net_load_weight or 0)
    quality_adjusted_quantity = Decimal(evaluation.quality_adjusted_quantity)
    if check_quantity:
        _assert_quantity_available(
            session,
            org_id=org_id,
            physical_quantity=physical_quantity,
            po_line=po_line,
            contract_line=contract_line,
        )
    if inspection.supplier_party_id is None or inspection.product_id is None:
        raise ReceiptSourceNotEligibleError()
    snapshot = _build_quality_snapshot(
        session,
        org_id=org_id,
        gate=gate,
        ticket=ticket,
        inspection=inspection,
        decision=decision,
        evaluation=evaluation,
        specification=specification,
    )
    return _ResolvedReceipt(
        gate=gate,
        ticket=ticket,
        inspection=inspection,
        decision=decision,
        evaluation=evaluation,
        specification=specification,
        contract=contract,
        purchase_order=po,
        purchase_order_line=po_line,
        contract_line=contract_line,
        supplier_party_id=inspection.supplier_party_id,
        product_id=inspection.product_id,
        product_variant_id=inspection.product_variant_id,
        contract_id=contract_id,
        purchase_order_id=po_id,
        purchase_order_line_id=None if po_line is None else po_line.id,
        contract_line_id=None if contract_line is None else contract_line.id,
        physical_quantity=physical_quantity,
        quality_adjusted_quantity=quality_adjusted_quantity,
        quality_snapshot=snapshot,
    )


def _raise_integrity(exc: IntegrityError, *, key: str | None = None) -> None:
    name = integrity_constraint_name(exc)
    if name in (_RECEIPT_GATE_INDEX, _RECEIPT_TICKET_INDEX, _RECEIPT_DECISION_INDEX):
        raise ReceiptDuplicateError() from exc
    if name in (
        _LOT_ORIGIN_UQ,
        _LOT_CODE_UQ,
        _TXN_SOURCE_UQ,
        _MOVEMENT_SOURCE_UQ,
        _BALANCE_KEY_UQ,
    ):
        raise ReceiptDuplicateError() from exc
    if name == _RECEIPT_NUMBER_UQ:
        raise ProcurementInvalidError("Receipt number conflict; retry the operation.") from exc
    if key is not None and name == _IDEMPOTENCY_UQ:
        raise IdempotencyConflictError() from exc
    raise exc


def _idempotent_receipt(
    session: SASession,
    *,
    org_id: uuid.UUID,
    operation: str,
    key: str | None,
    digest: str,
) -> PurchaseReceipt | None:
    existing = common.idempotency_lookup(session, org_id, operation, key, digest)
    if existing is None:
        return None
    row = PurchaseReceiptRepository(session).get_in_org(existing.resource_id, org_id)
    if row is None:
        raise IdempotencyConflictError()
    return row


def handle_create_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    quality_inspection_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    location_id: uuid.UUID,
    receipt_date: date | None = None,
    notes: str | None = None,
    idempotency_key: str | None = None,
) -> PurchaseReceipt:
    if not context.has(perms.PURCHASE_RECEIPTS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    business_date = validate_receipt_date(receipt_date)
    cleaned_notes = normalize_optional_text(notes, field="notes", max_length=2000)
    digest = common.request_hash(
        {
            "quality_inspection_id": str(quality_inspection_id),
            "warehouse_id": str(warehouse_id),
            "location_id": str(location_id),
            "receipt_date": None if receipt_date is None else business_date.isoformat(),
            "notes": cleaned_notes,
        }
    )
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.create",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    resolved = _resolve_eligible_source(
        session,
        context=context,
        org_id=org_id,
        inspection_id=quality_inspection_id,
        receipt_date=business_date,
        warehouse_id=warehouse_id,
        location_id=location_id,
        lock=True,
        check_quantity=False,
    )
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.create",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    receipt_repo = PurchaseReceiptRepository(session)
    if receipt_repo.active_for_gate(resolved.gate.id, org_id) is not None:
        raise ReceiptDuplicateError()
    if receipt_repo.active_for_ticket(resolved.ticket.id, org_id) is not None:
        raise ReceiptDuplicateError()
    if receipt_repo.active_for_decision(resolved.decision.id, org_id) is not None:
        raise ReceiptDuplicateError()
    _assert_quantity_available(
        session,
        org_id=org_id,
        physical_quantity=resolved.physical_quantity,
        po_line=resolved.purchase_order_line,
        contract_line=resolved.contract_line,
    )
    period_key = str(business_date.year)
    sequence = DocumentSequenceRepository(session).next_number(
        org_id, "purchase_receipt", period_key
    )
    receipt = PurchaseReceipt(
        id=uuid7(),
        organization_id=org_id,
        branch_id=resolved.ticket.branch_id,
        receipt_number=common.document_number("purchase_receipt", period_key, sequence),
        status=RECEIPT_STATUS_DRAFT,
        receipt_date=business_date,
        supplier_party_id=resolved.supplier_party_id,
        product_id=resolved.product_id,
        product_variant_id=resolved.product_variant_id,
        contract_id=resolved.contract_id,
        purchase_order_id=resolved.purchase_order_id,
        purchase_order_line_id=resolved.purchase_order_line_id,
        contract_line_id=resolved.contract_line_id,
        gate_entry_id=resolved.gate.id,
        weighbridge_ticket_id=resolved.ticket.id,
        quality_inspection_id=resolved.inspection.id,
        quality_decision_id=resolved.decision.id,
        quality_evaluation_id=resolved.evaluation.id,
        specification_id=resolved.specification.id,
        warehouse_id=warehouse_id,
        location_id=location_id,
        physical_quantity=resolved.physical_quantity,
        inventory_quantity=resolved.physical_quantity,
        quality_adjusted_quantity=resolved.quality_adjusted_quantity,
        unit_code="KG",
        quality_snapshot=resolved.quality_snapshot,
        notes=cleaned_notes,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    receipt_repo.add(receipt)
    common.idempotency_stage(session, org_id, "purchase_receipt.create", key, digest, receipt.id)
    _audit_receipt(
        session,
        context,
        action=PROCUREMENT_PURCHASE_RECEIPT_CREATED,
        receipt=receipt,
        metadata={
            "previous_status": None,
            "quality_outcome": resolved.decision.outcome,
            "specification_code": resolved.specification.code,
            "specification_version": resolved.specification.spec_version,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "purchase_receipt.create", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = receipt_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        _raise_integrity(exc, key=key)
        raise
    return receipt


def handle_update_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    receipt_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> PurchaseReceipt:
    if not context.has(perms.PURCHASE_RECEIPTS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    unknown = set(changes) - _UPDATABLE_DRAFT_FIELDS
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    receipt = PurchaseReceiptRepository(session).get_for_update(receipt_id, org_id)
    if receipt is None:
        raise PurchaseReceiptNotFoundError()
    common.check_expected_version(receipt.version, expected_version)
    if receipt.status != RECEIPT_STATUS_DRAFT:
        raise ReceiptNotDraftError()
    for required_field in ("warehouse_id", "location_id", "receipt_date"):
        if required_field in changes and changes[required_field] is None:
            raise PurchaseReceiptInvalidError(f"{required_field} cannot be null.")
    new_warehouse = changes.get("warehouse_id", receipt.warehouse_id)
    new_location = changes.get("location_id", receipt.location_id)
    new_date = validate_receipt_date(changes.get("receipt_date", receipt.receipt_date))
    changed: list[str] = []
    if new_date != receipt.receipt_date and receipt.contract_id is not None:
        contract = ContractRepository(session).get_in_org(
            receipt.contract_id, receipt.organization_id
        )
        if (
            contract is None
            or contract.branch_id != receipt.branch_id
            or contract.status != CONTRACT_STATUS_APPROVED
            or new_date < contract.effective_date
            or new_date > contract.expiry_date
        ):
            raise ReceiptCommitmentNotEligibleError()
    if new_warehouse != receipt.warehouse_id or new_location != receipt.location_id:
        _validate_destination(
            session,
            org_id=org_id,
            branch_id=receipt.branch_id,
            warehouse_id=new_warehouse,
            location_id=new_location,
        )
    if new_warehouse != receipt.warehouse_id:
        receipt.warehouse_id = new_warehouse
        changed.append("warehouse_id")
    if new_location != receipt.location_id:
        receipt.location_id = new_location
        changed.append("location_id")
    if new_date != receipt.receipt_date:
        receipt.receipt_date = new_date
        changed.append("receipt_date")
    if "notes" in changes:
        cleaned_notes = normalize_optional_text(changes["notes"], field="notes", max_length=2000)
        if cleaned_notes != receipt.notes:
            receipt.notes = cleaned_notes
            changed.append("notes")
    if not changed:
        return receipt
    receipt.updated_by_id = context.user_id
    receipt.version += 1
    _audit_receipt(
        session,
        context,
        action=PROCUREMENT_PURCHASE_RECEIPT_UPDATED,
        receipt=receipt,
        metadata={"changed_fields": sorted(changed), "previous_status": receipt.status},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_integrity(exc)
    return receipt


def handle_post_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    receipt_id: uuid.UUID,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> PurchaseReceipt:
    if not context.has(perms.PURCHASE_RECEIPTS_POST):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {"receipt_id": str(receipt_id), "expected_version": expected_version}
    )
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.post",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    receipt_repo = PurchaseReceiptRepository(session)
    receipt = receipt_repo.get_for_update(receipt_id, org_id)
    if receipt is None:
        raise PurchaseReceiptNotFoundError()
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.post",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    common.check_expected_version(receipt.version, expected_version)
    if receipt.status != RECEIPT_STATUS_DRAFT:
        raise ReceiptNotDraftError()
    resolved = _resolve_eligible_source(
        session,
        context=context,
        org_id=org_id,
        inspection_id=receipt.quality_inspection_id,
        receipt_date=receipt.receipt_date,
        warehouse_id=receipt.warehouse_id,
        location_id=receipt.location_id,
        lock=True,
        check_quantity=True,
    )
    if (
        resolved.ticket.id != receipt.weighbridge_ticket_id
        or resolved.gate.id != receipt.gate_entry_id
        or resolved.inspection.id != receipt.quality_inspection_id
        or resolved.decision.id != receipt.quality_decision_id
        or resolved.evaluation.id != receipt.quality_evaluation_id
        or resolved.specification.id != receipt.specification_id
        or resolved.supplier_party_id != receipt.supplier_party_id
        or resolved.product_id != receipt.product_id
        or resolved.product_variant_id != receipt.product_variant_id
        or resolved.contract_id != receipt.contract_id
        or resolved.purchase_order_id != receipt.purchase_order_id
        or resolved.purchase_order_line_id != receipt.purchase_order_line_id
        or resolved.contract_line_id != receipt.contract_line_id
        or resolved.physical_quantity != Decimal(receipt.physical_quantity)
        or resolved.quality_adjusted_quantity != Decimal(receipt.quality_adjusted_quantity)
    ):
        raise ReceiptSourceNotEligibleError()
    assert_receipt_transition(receipt.status, RECEIPT_STATUS_POSTED)
    now = datetime.now(UTC)
    try:
        stock = receive_purchase_lot(
            session,
            org_id=org_id,
            branch_id=receipt.branch_id,
            actor_id=context.user_id,
            receipt_id=receipt.id,
            receipt_number=receipt.receipt_number,
            location_id=receipt.location_id,
            product_id=receipt.product_id,
            product_variant_id=receipt.product_variant_id,
            supplier_party_id=receipt.supplier_party_id,
            quantity=Decimal(receipt.physical_quantity),
        )
    except InventoryLotConflictError as exc:
        session.rollback()
        raise ReceiptDuplicateError() from exc
    except IntegrityError as exc:
        session.rollback()
        _raise_integrity(exc, key=key)
        raise
    receipt.status = RECEIPT_STATUS_POSTED
    receipt.posted_at = now
    receipt.posted_by_id = context.user_id
    receipt.lot_id = stock.lot_id
    receipt.inventory_transaction_id = stock.transaction_id
    receipt.inventory_movement_id = stock.movement_id
    receipt.updated_by_id = context.user_id
    receipt.version += 1
    _audit_receipt(
        session,
        context,
        action=PROCUREMENT_PURCHASE_RECEIPT_POSTED,
        receipt=receipt,
        metadata={
            "previous_status": RECEIPT_STATUS_DRAFT,
            "lot_code": stock.lot_code,
            "inventory_balance_id": str(stock.balance_id),
        },
    )
    common.idempotency_stage(session, org_id, "purchase_receipt.post", key, digest, receipt.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "purchase_receipt.post", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = receipt_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        if name in (
            _RECEIPT_GATE_INDEX,
            _RECEIPT_TICKET_INDEX,
            _RECEIPT_DECISION_INDEX,
            _LOT_ORIGIN_UQ,
            _LOT_CODE_UQ,
            _TXN_SOURCE_UQ,
            _MOVEMENT_SOURCE_UQ,
            _BALANCE_KEY_UQ,
        ):
            raise ReceiptDuplicateError() from exc
        if name == _IDEMPOTENCY_UQ:
            raise IdempotencyConflictError() from exc
        raise
    return receipt


def handle_cancel_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    receipt_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> PurchaseReceipt:
    if not context.has(perms.PURCHASE_RECEIPTS_CANCEL):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "receipt_id": str(receipt_id),
            "reason": cleaned_reason,
            "expected_version": expected_version,
        }
    )
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.cancel",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    receipt_repo = PurchaseReceiptRepository(session)
    receipt = receipt_repo.get_for_update(receipt_id, org_id)
    if receipt is None:
        raise PurchaseReceiptNotFoundError()
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.cancel",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    common.check_expected_version(receipt.version, expected_version)
    if receipt.status != RECEIPT_STATUS_DRAFT:
        raise ReceiptNotDraftError()
    assert_receipt_transition(receipt.status, RECEIPT_STATUS_CANCELLED)
    now = datetime.now(UTC)
    receipt.status = RECEIPT_STATUS_CANCELLED
    receipt.cancelled_at = now
    receipt.cancelled_by_id = context.user_id
    receipt.cancel_reason = cleaned_reason
    receipt.updated_by_id = context.user_id
    receipt.version += 1
    _audit_receipt(
        session,
        context,
        action=PROCUREMENT_PURCHASE_RECEIPT_CANCELLED,
        receipt=receipt,
        metadata={
            "previous_status": RECEIPT_STATUS_DRAFT,
            "reason": cleaned_reason,
        },
    )
    common.idempotency_stage(session, org_id, "purchase_receipt.cancel", key, digest, receipt.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None and name == _IDEMPOTENCY_UQ:
            record = IdempotencyRepository(session).find(org_id, "purchase_receipt.cancel", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = receipt_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return receipt


def handle_reverse_receipt(
    session: SASession,
    context: AuthorizationContext,
    *,
    receipt_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> PurchaseReceipt:
    if not context.has(perms.PURCHASE_RECEIPTS_REVERSE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "receipt_id": str(receipt_id),
            "reason": cleaned_reason,
            "expected_version": expected_version,
        }
    )
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.reverse",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    receipt_repo = PurchaseReceiptRepository(session)
    receipt = receipt_repo.get_for_update(receipt_id, org_id)
    if receipt is None:
        raise PurchaseReceiptNotFoundError()
    existing = _idempotent_receipt(
        session,
        org_id=org_id,
        operation="purchase_receipt.reverse",
        key=key,
        digest=digest,
    )
    if existing is not None:
        return existing
    common.check_expected_version(receipt.version, expected_version)
    if receipt.status != RECEIPT_STATUS_POSTED:
        raise ReceiptNotPostedError()
    assert_receipt_transition(receipt.status, RECEIPT_STATUS_REVERSED)
    if receipt.inventory_transaction_id is None:
        raise ReceiptReversalNotAllowedError()
    try:
        reversal = reverse_purchase_lot(
            session,
            org_id=org_id,
            actor_id=context.user_id,
            receipt_id=receipt.id,
            receipt_number=receipt.receipt_number,
            original_transaction_id=receipt.inventory_transaction_id,
        )
    except InventoryQuantityUnavailableError as exc:
        session.rollback()
        raise ReceiptReversalNotAllowedError() from exc
    except InventoryLotConflictError as exc:
        session.rollback()
        raise ReceiptNotPostedError() from exc
    except IntegrityError as exc:
        session.rollback()
        _raise_integrity(exc, key=key)
        raise
    now = datetime.now(UTC)
    receipt.status = RECEIPT_STATUS_REVERSED
    receipt.reversed_at = now
    receipt.reversed_by_id = context.user_id
    receipt.reverse_reason = cleaned_reason
    receipt.reversal_transaction_id = reversal.transaction_id
    receipt.reversal_movement_id = reversal.movement_id
    receipt.updated_by_id = context.user_id
    receipt.version += 1
    _audit_receipt(
        session,
        context,
        action=PROCUREMENT_PURCHASE_RECEIPT_REVERSED,
        receipt=receipt,
        metadata={
            "previous_status": RECEIPT_STATUS_POSTED,
            "reason": cleaned_reason,
            "inventory_balance_id": str(reversal.balance_id),
        },
    )
    common.idempotency_stage(session, org_id, "purchase_receipt.reverse", key, digest, receipt.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            record = IdempotencyRepository(session).find(org_id, "purchase_receipt.reverse", key)
            if record is not None:
                if record.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = receipt_repo.get_in_org(record.resource_id, org_id)
                if found is not None:
                    return found
        if name in (
            _TXN_SOURCE_UQ,
            _MOVEMENT_SOURCE_UQ,
            _BALANCE_KEY_UQ,
            _LOT_ORIGIN_UQ,
            _LOT_CODE_UQ,
        ):
            raise ReceiptNotPostedError() from exc
        if name == _IDEMPOTENCY_UQ:
            raise IdempotencyConflictError() from exc
        raise
    return receipt
