"""Procurement read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class ContractLineView:
    id: uuid.UUID
    contract_id: uuid.UUID
    line_number: int
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contracted_quantity: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None
    delivery_window_start_date: date | None
    delivery_window_end_date: date | None
    commercial_notes: str | None
    line_amount: Decimal
    calculation_trace: dict[str, str]
    allocated_quantity: Decimal
    remaining_quantity: Decimal
    received_quantity_kg: Decimal
    remaining_receivable_quantity_kg: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ContractView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    contract_number: str
    supplier_party_id: uuid.UUID
    contract_date: date
    effective_date: date
    expiry_date: date
    currency: str
    status: str
    external_ref: str | None
    notes: str | None
    delivery_terms: str | None
    payment_terms: str | None
    commercial_terms: str | None
    revision: int
    version: int
    total_amount: Decimal
    submitted_at: datetime | None
    submitted_by_id: uuid.UUID | None
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    closed_at: datetime | None
    closed_by_id: uuid.UUID | None
    close_reason: str | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class ContractDetailView:
    contract: ContractView
    lines: tuple[ContractLineView, ...]


@dataclass(frozen=True)
class PurchaseOrderLineView:
    id: uuid.UUID
    purchase_order_id: uuid.UUID
    line_number: int
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    ordered_quantity: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    line_amount: Decimal
    calculation_trace: dict[str, str]
    expected_delivery_date: date | None
    commercial_terms: str | None
    received_quantity_kg: Decimal
    remaining_receivable_quantity_kg: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PurchaseOrderView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    order_number: str
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None
    order_date: date
    expected_delivery_date: date | None
    delivery_window_start_date: date | None
    delivery_window_end_date: date | None
    currency: str
    status: str
    external_ref: str | None
    notes: str | None
    delivery_terms: str | None
    payment_terms: str | None
    commercial_terms: str | None
    version: int
    total_amount: Decimal
    submitted_at: datetime | None
    submitted_by_id: uuid.UUID | None
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class PurchaseOrderDetailView:
    purchase_order: PurchaseOrderView
    lines: tuple[PurchaseOrderLineView, ...]


# --- P3.2: gate entry, weighbridge station, ticket, and measurement views ---


@dataclass(frozen=True)
class WeighbridgeStationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class GateEntryView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    gate_entry_number: str
    vehicle_registration_display: str
    vehicle_registration_normalized: str
    vehicle_type: str | None
    trailer_registration: str | None
    trailer_registration_normalized: str | None
    transporter_party_id: uuid.UUID | None
    supplier_party_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    expected_product_id: uuid.UUID | None
    expected_product_variant_id: uuid.UUID | None
    entry_purpose: str | None
    remarks: str | None
    status: str
    arrival_at: datetime
    departure_at: datetime | None
    departed_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class WeighmentEventView:
    id: uuid.UUID
    ticket_id: uuid.UUID
    gate_entry_id: uuid.UUID
    station_id: uuid.UUID
    measurement_role: str
    sequence_no: int
    weight_value: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    dimension_code: str
    canonical_weight: Decimal
    entry_source: str
    is_active: bool
    supersedes_event_id: uuid.UUID | None
    reweigh_reason: str | None
    measured_at: datetime
    recorded_at: datetime
    recorded_by_id: uuid.UUID


@dataclass(frozen=True)
class WeighbridgeTicketView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    gate_entry_id: uuid.UUID
    ticket_number: str
    station_id: uuid.UUID
    status: str
    replaces_ticket_id: uuid.UUID | None
    loaded_weighment_event_id: uuid.UUID | None
    empty_weighment_event_id: uuid.UUID | None
    loaded_weight_canonical: Decimal | None
    empty_weight_canonical: Decimal | None
    net_load_weight: Decimal | None
    net_load_unit_code: str | None
    finalized_at: datetime | None
    finalized_by_id: uuid.UUID | None
    voided_at: datetime | None
    voided_by_id: uuid.UUID | None
    void_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class GateEntryDetailView:
    gate_entry: GateEntryView
    ticket: WeighbridgeTicketView | None
    measurements: tuple[WeighmentEventView, ...]


@dataclass(frozen=True)
class WeighbridgeTicketDetailView:
    ticket: WeighbridgeTicketView
    gate_entry: GateEntryView
    measurements: tuple[WeighmentEventView, ...]


# --- P3.3: quality specifications, inspections, evaluations, and decisions ---


@dataclass(frozen=True)
class QualityParameterView:
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    description: str | None
    value_kind: str
    min_value: Decimal
    max_value: Decimal
    decimal_places: int
    measurement_method: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class DeductionPolicyView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    code: str
    policy_version: int
    description: str | None
    policy_type: str
    parameter_id: uuid.UUID | None
    reference_value: Decimal | None
    calculation_basis: str
    fixed_mass_kg: Decimal | None
    tare_per_package_kg: Decimal | None
    rounding_scale: int
    rounding_mode: str
    affects: str
    effective_from: date
    effective_to: date | None
    status: str
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    activated_at: datetime | None
    activated_by_id: uuid.UUID | None
    retired_at: datetime | None
    retired_by_id: uuid.UUID | None
    retire_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class QualitySpecificationRequirementView:
    id: uuid.UUID
    specification_id: uuid.UUID
    sequence_no: int
    parameter_id: uuid.UUID
    parameter_code: str
    parameter_name: str
    parameter_min_value: Decimal
    parameter_max_value: Decimal
    parameter_decimal_places: int
    reference_value: Decimal | None
    min_acceptable: Decimal | None
    max_acceptable: Decimal | None
    warning_threshold: Decimal | None
    rejection_threshold: Decimal | None
    required: bool
    deduction_policy_id: uuid.UUID | None
    deduction_policy_code: str | None
    deduction_policy_version: int | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class QualitySpecificationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    code: str
    spec_version: int
    description: str | None
    contract_id: uuid.UUID | None
    product_id: uuid.UUID | None
    packaging_policy_id: uuid.UUID | None
    effective_from: date
    effective_to: date | None
    status: str
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    activated_at: datetime | None
    activated_by_id: uuid.UUID | None
    retired_at: datetime | None
    retired_by_id: uuid.UUID | None
    retire_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID
    requirement_count: int = 0


@dataclass(frozen=True)
class QualitySpecificationDetailView:
    specification: QualitySpecificationView
    requirements: tuple[QualitySpecificationRequirementView, ...]


@dataclass(frozen=True)
class QualityInspectionView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    inspection_number: str
    gate_entry_id: uuid.UUID
    weighbridge_ticket_id: uuid.UUID
    supplier_party_id: uuid.UUID | None
    product_id: uuid.UUID | None
    product_variant_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    specification_id: uuid.UUID
    status: str
    inspection_date: date
    inspected_at: datetime
    recorded_at: datetime
    inspection_method: str | None
    designated_sample_id: uuid.UUID | None
    designated_sample_reason: str | None
    current_evaluation_id: uuid.UUID | None
    reinspects_inspection_id: uuid.UUID | None
    reinspection_reason: str | None
    superseded_by_inspection_id: uuid.UUID | None
    superseded_at: datetime | None
    voided_at: datetime | None
    voided_by_id: uuid.UUID | None
    void_reason: str | None
    finalized_at: datetime | None
    finalized_by_id: uuid.UUID | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class QualitySampleView:
    id: uuid.UUID
    inspection_id: uuid.UUID
    sequence_no: int
    collected_at: datetime
    collected_by_id: uuid.UUID
    notes: str | None
    created_at: datetime


@dataclass(frozen=True)
class QualityObservationView:
    id: uuid.UUID
    inspection_id: uuid.UUID
    sample_id: uuid.UUID
    parameter_id: uuid.UUID
    parameter_code: str
    parameter_name: str
    sequence_no: int
    observed_value: Decimal
    measurement_method: str | None
    is_active: bool
    supersedes_observation_id: uuid.UUID | None
    correction_reason: str | None
    measured_at: datetime
    recorded_at: datetime
    recorded_by_id: uuid.UUID


@dataclass(frozen=True)
class QualityEvaluationDeductionView:
    id: uuid.UUID
    evaluation_id: uuid.UUID
    sequence_no: int
    rule_key: str
    policy_id: uuid.UUID
    policy_code: str
    policy_version: int
    policy_type: str
    parameter_id: uuid.UUID | None
    calculation_basis: str
    basis_quantity: Decimal
    unrounded_amount: str
    deduction_amount: Decimal
    explanation: str
    affects: str


@dataclass(frozen=True)
class QualityEvaluationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    inspection_id: uuid.UUID
    sequence_no: int
    specification_id: uuid.UUID
    physical_net_load: Decimal
    physical_net_load_unit_code: str
    total_deduction: Decimal
    quality_adjusted_quantity: Decimal
    recommendation: str
    mandatory_rejection: bool
    warnings: tuple[str, ...]
    calculation_version: str
    inputs: dict[str, object]
    specification_snapshot: dict[str, object]
    calculated_at: datetime
    calculated_by_id: uuid.UUID


@dataclass(frozen=True)
class QualityEvaluationDetailView:
    evaluation: QualityEvaluationView
    deduction_lines: tuple[QualityEvaluationDeductionView, ...]


@dataclass(frozen=True)
class QualityDecisionView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    inspection_id: uuid.UUID
    evaluation_id: uuid.UUID
    weighbridge_ticket_id: uuid.UUID
    outcome: str
    calculated_recommendation: str
    reason: str | None
    is_override: bool
    override_reason: str | None
    override_authorized_by_id: uuid.UUID | None
    override_authorized_at: datetime | None
    is_authoritative: bool
    superseded_at: datetime | None
    decided_at: datetime
    decided_by_id: uuid.UUID


@dataclass(frozen=True)
class QualityInspectionDetailView:
    inspection: QualityInspectionView
    samples: tuple[QualitySampleView, ...]
    observations: tuple[QualityObservationView, ...]
    current_evaluation: QualityEvaluationView | None
    decision: QualityDecisionView | None


# --- P3.4: purchase receipt views ---


@dataclass(frozen=True)
class PurchaseReceiptMovementView:
    id: uuid.UUID
    transaction_id: uuid.UUID
    movement_kind: str
    location_id: uuid.UUID
    lot_id: uuid.UUID
    quantity_delta: Decimal
    unit_code: str
    source_module: str
    source_document_id: uuid.UUID
    source_line_no: int
    source_document_number: str
    posted_at: datetime
    posted_by_id: uuid.UUID


@dataclass(frozen=True)
class PurchaseReceiptView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    receipt_number: str
    status: str
    receipt_date: date
    supplier_party_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    gate_entry_id: uuid.UUID
    weighbridge_ticket_id: uuid.UUID
    quality_inspection_id: uuid.UUID
    quality_decision_id: uuid.UUID
    quality_evaluation_id: uuid.UUID
    specification_id: uuid.UUID
    warehouse_id: uuid.UUID
    location_id: uuid.UUID
    lot_id: uuid.UUID | None
    inventory_transaction_id: uuid.UUID | None
    inventory_movement_id: uuid.UUID | None
    physical_quantity: Decimal
    inventory_quantity: Decimal
    quality_adjusted_quantity: Decimal
    unit_code: str
    quality_snapshot: dict[str, object]
    notes: str | None
    version: int
    posted_at: datetime | None
    posted_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    reversed_at: datetime | None
    reversed_by_id: uuid.UUID | None
    reverse_reason: str | None
    reversal_transaction_id: uuid.UUID | None
    reversal_movement_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID
    lot_code: str | None
    inventory_movements: tuple[PurchaseReceiptMovementView, ...]
    source_ticket_status: str | None
    quality_decision_authoritative: bool | None
    source_evidence_valid: bool


# --- P3.5: procurement reconciliation and settlement preparation views ---


@dataclass(frozen=True)
class ReconciliationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    reconciliation_number: str
    scope_type: str
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    currency: str
    status: str
    reconciliation_date: date
    notes: str | None
    version: int
    approved_calculation_id: uuid.UUID | None
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    superseded_at: datetime | None
    superseded_by_id: uuid.UUID | None
    supersede_reason: str | None
    superseded_by_reconciliation_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class ReconciliationCalculationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    reconciliation_id: uuid.UUID
    version_no: int
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    currency: str
    source_fingerprint: str
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    source_snapshot: dict[str, object]
    calculated_at: datetime
    calculated_by_id: uuid.UUID


@dataclass(frozen=True)
class ReconciliationLineDiscrepancySummaryView:
    total_count: int
    open_count: int
    resolved_count: int
    superseded_count: int
    open_blocking_count: int
    open_warning_count: int
    open_info_count: int
    discrepancy_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class ReconciliationLineView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    calculation_id: uuid.UUID
    line_sequence: int
    line_type: str
    line_number: int
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    contracted_quantity: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None
    currency: str
    contracted_quantity_kg: Decimal
    allowed_quantity_kg: Decimal
    weighed_quantity_kg: Decimal
    inspected_quantity_kg: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    quality_deduction_quantity_kg: Decimal
    remaining_contractual_quantity_kg: Decimal
    outstanding_quantity_kg: Decimal
    over_received_quantity_kg: Decimal
    reversed_quantity_kg: Decimal
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    pricing_snapshot: dict[str, object]
    adjustment_snapshot: list[dict[str, object]]
    discrepancy_summary: ReconciliationLineDiscrepancySummaryView


@dataclass(frozen=True)
class ReconciliationReceiptView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    calculation_id: uuid.UUID
    receipt_id: uuid.UUID
    receipt_number: str
    receipt_date: date
    supplier_party_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    gate_entry_id: uuid.UUID
    weighbridge_ticket_id: uuid.UUID
    quality_inspection_id: uuid.UUID
    quality_decision_id: uuid.UUID
    quality_evaluation_id: uuid.UUID
    specification_id: uuid.UUID
    weighed_quantity_kg: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    quality_deduction_quantity_kg: Decimal
    source_evidence_valid: bool
    source_snapshot: dict[str, object]


@dataclass(frozen=True)
class ReconciliationAdjustmentView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    calculation_id: uuid.UUID
    calculation_line_id: uuid.UUID
    receipt_id: uuid.UUID
    evaluation_id: uuid.UUID
    sequence_no: int
    rule_key: str
    policy_id: uuid.UUID
    policy_code: str
    policy_version: int
    policy_type: str
    parameter_id: uuid.UUID | None
    calculation_basis: str
    basis_quantity: Decimal
    deduction_quantity: Decimal
    explanation: str
    affects: str


@dataclass(frozen=True)
class ReconciliationDiscrepancyView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    reconciliation_id: uuid.UUID
    calculation_id: uuid.UUID
    calculation_line_id: uuid.UUID | None
    source_receipt_id: uuid.UUID | None
    discrepancy_key: str
    discrepancy_type: str
    severity: str
    description: str
    expected_value: str | None
    actual_value: str | None
    difference: str | None
    value_unit: str | None
    value_kind: str
    status: str
    resolution_reason: str | None
    resolution_evidence_reference: str | None
    resolved_at: datetime | None
    resolved_by_id: uuid.UUID | None
    superseded_at: datetime | None
    superseded_by_calculation_id: uuid.UUID | None
    version: int
    created_at: datetime


@dataclass(frozen=True)
class SettlementPreparationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    preparation_number: str
    reconciliation_id: uuid.UUID
    calculation_id: uuid.UUID
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    currency: str
    status: str
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    approved_at: datetime
    approved_by_id: uuid.UUID
    supporting_snapshot: dict[str, object]
    notes: str | None
    prepared_at: datetime
    prepared_by_id: uuid.UUID
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ReconciliationBreakdownView:
    reconciliation: ReconciliationView
    calculation: ReconciliationCalculationView
    lines: tuple[ReconciliationLineView, ...]
    receipts: tuple[ReconciliationReceiptView, ...]
    adjustments: tuple[ReconciliationAdjustmentView, ...]
    discrepancies: tuple[ReconciliationDiscrepancyView, ...]
    settlement_preparations: tuple[SettlementPreparationView, ...]


@dataclass(frozen=True)
class SupplierReconciliationCurrencySummaryView:
    currency: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    actual_payments_amount: Decimal | None
    actual_payments_status: str


@dataclass(frozen=True)
class SupplierContractSummaryView:
    contract_id: uuid.UUID
    branch_id: uuid.UUID
    currency: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    reconciliation_ids: tuple[uuid.UUID, ...]
    settlement_preparation_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class SupplierPurchaseOrderSummaryView:
    purchase_order_id: uuid.UUID
    contract_id: uuid.UUID | None
    branch_id: uuid.UUID
    currency: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    reconciliation_ids: tuple[uuid.UUID, ...]
    settlement_preparation_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class SupplierReconciliationItemView:
    reconciliation_id: uuid.UUID
    reconciliation_number: str
    status: str
    scope_type: str
    branch_id: uuid.UUID
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    currency: str
    calculation_id: uuid.UUID | None
    calculation_version: int | None
    proposed_payable_amount: Decimal
    approved_at: datetime | None
    settlement_preparation_ids: tuple[uuid.UUID, ...]
    contract_line_ids: tuple[uuid.UUID, ...]
    purchase_order_line_ids: tuple[uuid.UUID, ...]
    receipt_ids: tuple[uuid.UUID, ...]
    gate_entry_ids: tuple[uuid.UUID, ...]
    weighbridge_ticket_ids: tuple[uuid.UUID, ...]
    quality_inspection_ids: tuple[uuid.UUID, ...]
    quality_decision_ids: tuple[uuid.UUID, ...]
    quality_evaluation_ids: tuple[uuid.UUID, ...]
    specification_ids: tuple[uuid.UUID, ...]
    discrepancy_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class SupplierSettlementPreparationItemView:
    preparation_id: uuid.UUID
    preparation_number: str
    reconciliation_id: uuid.UUID
    status: str
    branch_id: uuid.UUID
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    currency: str
    proposed_payable_amount: Decimal
    prepared_at: datetime


@dataclass(frozen=True)
class SupplierReconciliationSummaryView:
    supplier_party_id: uuid.UUID
    branch_id: uuid.UUID | None
    currencies: tuple[SupplierReconciliationCurrencySummaryView, ...]
    contracts: tuple[SupplierContractSummaryView, ...]
    purchase_orders: tuple[SupplierPurchaseOrderSummaryView, ...]
    reconciliations: tuple[SupplierReconciliationItemView, ...]
    settlement_preparations: tuple[SupplierSettlementPreparationItemView, ...]
    actual_payments_amount: None
    actual_payments_status: str


@dataclass(frozen=True)
class ContractReconciliationLineSummaryView:
    contract_line_id: uuid.UUID | None
    purchase_order_line_ids: tuple[uuid.UUID, ...]
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    currency: str
    contracted_quantity: Decimal
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    contracted_quantity_kg: Decimal
    allowed_quantity_kg: Decimal
    weighed_quantity_kg: Decimal
    inspected_quantity_kg: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    quality_deduction_quantity_kg: Decimal
    remaining_contractual_quantity_kg: Decimal
    outstanding_quantity_kg: Decimal
    over_received_quantity_kg: Decimal
    reversed_quantity_kg: Decimal
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    reconciliation_ids: tuple[uuid.UUID, ...]
    open_blocking_discrepancy_count: int
    open_warning_discrepancy_count: int


@dataclass(frozen=True)
class ContractReconciliationItemView:
    reconciliation_id: uuid.UUID
    reconciliation_number: str
    status: str
    scope_type: str
    purchase_order_id: uuid.UUID | None
    calculation_id: uuid.UUID | None
    calculation_version: int | None
    currency: str
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    open_blocking_discrepancy_count: int
    open_warning_discrepancy_count: int
    approved_at: datetime | None
    settlement_preparation_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class ContractReconciliationDiscrepancySummaryView:
    total_count: int
    open_count: int
    resolved_count: int
    superseded_count: int
    open_blocking_count: int
    open_warning_count: int
    open_info_count: int


@dataclass(frozen=True)
class ContractReconciliationSummaryView:
    contract_id: uuid.UUID
    contract_number: str
    branch_id: uuid.UUID
    supplier_party_id: uuid.UUID
    currency: str
    status: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    actual_payments_amount: None
    actual_payments_status: str
    lines: tuple[ContractReconciliationLineSummaryView, ...]
    reconciliations: tuple[ContractReconciliationItemView, ...]
    discrepancies: ContractReconciliationDiscrepancySummaryView
    settlement_preparation_ids: tuple[uuid.UUID, ...]
