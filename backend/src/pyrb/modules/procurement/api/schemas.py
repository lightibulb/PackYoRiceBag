"""Procurement HTTP edge schemas (P3.1). Shape validation only.

Protected fields (ids, number, status, revision, version, totals, approval and
cancellation metadata, organization_id, actors) are ABSENT from request models:
mass assignment is impossible by construction. Decimal values serialize as JSON
strings via pydantic v2, never binary floats.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ContractCreateRequest(BaseModel):
    branch_id: uuid.UUID
    supplier_party_id: uuid.UUID
    contract_date: date
    effective_date: date
    expiry_date: date
    currency: str = Field(min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class ContractUpdateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class ContractLineCreateRequest(BaseModel):
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None = None
    contracted_quantity: Decimal
    unit_id: uuid.UUID
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractLineUpdateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    product_variant_id: uuid.UUID | None = None
    contracted_quantity: Decimal | None = None
    unit_id: uuid.UUID | None = None
    price_basis_quantity: Decimal | None = None
    price_basis_unit_id: uuid.UUID | None = None
    unit_price: Decimal | None = None
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractLineAmendRequest(BaseModel):
    line_id: uuid.UUID
    contracted_quantity: Decimal | None = None
    unit_price: Decimal | None = None
    price_basis_quantity: Decimal | None = None
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractAmendRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    effective_date: date | None = None
    expiry_date: date | None = None
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None
    lines: list[ContractLineAmendRequest] | None = None


class ReasonRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class ContractLineResponse(BaseModel):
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


class ContractResponse(BaseModel):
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


class ContractDetailResponse(BaseModel):
    contract: ContractResponse
    lines: list[ContractLineResponse]


class PurchaseOrderCreateRequest(BaseModel):
    branch_id: uuid.UUID
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None = None
    order_date: date
    expected_delivery_date: date | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    currency: str = Field(min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class PurchaseOrderUpdateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    order_date: date | None = None
    expected_delivery_date: date | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineCreateRequest(BaseModel):
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None = None
    contract_line_id: uuid.UUID | None = None
    ordered_quantity: Decimal
    unit_id: uuid.UUID
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    unit_price: Decimal
    expected_delivery_date: date | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineUpdateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    product_variant_id: uuid.UUID | None = None
    contract_line_id: uuid.UUID | None = None
    ordered_quantity: Decimal | None = None
    unit_id: uuid.UUID | None = None
    price_basis_quantity: Decimal | None = None
    price_basis_unit_id: uuid.UUID | None = None
    unit_price: Decimal | None = None
    expected_delivery_date: date | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineResponse(BaseModel):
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


class PurchaseOrderResponse(BaseModel):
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


class PurchaseOrderDetailResponse(BaseModel):
    purchase_order: PurchaseOrderResponse
    lines: list[PurchaseOrderLineResponse]


# --- P3.2: weighbridge station schemas ---


class _StrictRequest(BaseModel):
    """Reject unknown fields so protected/calculated values cannot be smuggled."""

    model_config = ConfigDict(extra="forbid")


class StationCreateRequest(_StrictRequest):
    branch_id: uuid.UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=100)


class StationUpdateRequest(_StrictRequest):
    name: str = Field(min_length=1, max_length=100)


class StationResponse(BaseModel):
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


# --- P3.2: gate entry schemas ---


class GateEntryRegisterRequest(_StrictRequest):
    branch_id: uuid.UUID
    vehicle_registration: str = Field(min_length=1, max_length=32)
    vehicle_type: str | None = Field(default=None, max_length=32)
    trailer_registration: str | None = Field(default=None, max_length=32)
    transporter_party_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    purchase_order_id: uuid.UUID | None = None
    purchase_order_line_id: uuid.UUID | None = None
    expected_product_id: uuid.UUID | None = None
    expected_product_variant_id: uuid.UUID | None = None
    entry_purpose: str | None = Field(default=None, max_length=64)
    remarks: str | None = Field(default=None, max_length=2000)


class GateEntryUpdateRequest(_StrictRequest):
    vehicle_registration: str | None = Field(default=None, max_length=32)
    vehicle_type: str | None = Field(default=None, max_length=32)
    trailer_registration: str | None = Field(default=None, max_length=32)
    transporter_party_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    purchase_order_id: uuid.UUID | None = None
    purchase_order_line_id: uuid.UUID | None = None
    expected_product_id: uuid.UUID | None = None
    expected_product_variant_id: uuid.UUID | None = None
    entry_purpose: str | None = Field(default=None, max_length=64)
    remarks: str | None = Field(default=None, max_length=2000)


class GateEntryDepartRequest(_StrictRequest):
    pass


class GateEntryCancelRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)


class GateEntryResponse(BaseModel):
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


class GateEntryDetailResponse(BaseModel):
    gate_entry: GateEntryResponse
    ticket: TicketResponse | None = None
    measurements: list[MeasurementResponse] = []


# --- P3.2: weighbridge ticket and measurement schemas ---


class TicketCreateRequest(_StrictRequest):
    gate_entry_id: uuid.UUID
    station_id: uuid.UUID
    replaces_ticket_id: uuid.UUID | None = None


class MeasurementRecordRequest(_StrictRequest):
    measurement_role: str  # 'loaded' | 'empty'
    weight_value: str  # decimal string to avoid floats
    unit_id: uuid.UUID
    measured_at: datetime


class ReweighRequest(_StrictRequest):
    measurement_role: str
    weight_value: str
    unit_id: uuid.UUID
    measured_at: datetime
    reweigh_reason: str = Field(min_length=1, max_length=2000)


class FinalizeRequest(_StrictRequest):
    pass


class VoidRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)


class MeasurementResponse(BaseModel):
    id: uuid.UUID
    ticket_id: uuid.UUID
    gate_entry_id: uuid.UUID
    station_id: uuid.UUID
    measurement_role: str
    sequence_no: int
    weight_value: str
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: str
    dimension_code: str
    canonical_weight: str
    entry_source: str
    is_active: bool
    supersedes_event_id: uuid.UUID | None
    reweigh_reason: str | None
    measured_at: datetime
    recorded_at: datetime
    recorded_by_id: uuid.UUID


class TicketResponse(BaseModel):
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
    loaded_weight_canonical: str | None
    empty_weight_canonical: str | None
    net_load_weight: str | None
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


class TicketDetailResponse(BaseModel):
    ticket: TicketResponse
    gate_entry: GateEntryResponse
    measurements: list[MeasurementResponse] = []


GateEntryDetailResponse.model_rebuild()
TicketDetailResponse.model_rebuild()


# --- P3.3: quality specification, inspection, evaluation, and decision schemas ---


class QualityParameterCreateRequest(_StrictRequest):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    min_value: str = "0"
    max_value: str = "100"
    decimal_places: int = Field(default=6, ge=0, le=6)
    measurement_method: str | None = Field(default=None, max_length=64)


class QualityParameterUpdateRequest(_StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    measurement_method: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class QualityParameterResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    description: str | None
    value_kind: str
    min_value: str
    max_value: str
    decimal_places: int
    measurement_method: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


class DeductionPolicyCreateRequest(_StrictRequest):
    code: str = Field(min_length=1, max_length=40)
    policy_type: str
    calculation_basis: str
    effective_from: date
    effective_to: date | None = None
    branch_id: uuid.UUID | None = None
    parameter_id: uuid.UUID | None = None
    reference_value: str | None = None
    fixed_mass_kg: str | None = None
    tare_per_package_kg: str | None = None
    rounding_scale: int = Field(default=12, ge=0, le=12)
    affects: str = "commercial_quantity"
    description: str | None = None


class DeductionPolicyUpdateRequest(_StrictRequest):
    branch_id: uuid.UUID | None = None
    description: str | None = None
    policy_type: str | None = None
    parameter_id: uuid.UUID | None = None
    reference_value: str | None = None
    calculation_basis: str | None = None
    fixed_mass_kg: str | None = None
    tare_per_package_kg: str | None = None
    rounding_scale: int | None = Field(default=None, ge=0, le=12)
    affects: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None


class DeductionPolicyResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    code: str
    policy_version: int
    description: str | None
    policy_type: str
    parameter_id: uuid.UUID | None
    reference_value: str | None
    calculation_basis: str
    fixed_mass_kg: str | None
    tare_per_package_kg: str | None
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


class QualityRequirementCreateRequest(_StrictRequest):
    parameter_id: uuid.UUID
    reference_value: str | None = None
    min_acceptable: str | None = None
    max_acceptable: str | None = None
    warning_threshold: str | None = None
    rejection_threshold: str | None = None
    required: bool = True
    deduction_policy_id: uuid.UUID | None = None


class QualityRequirementUpdateRequest(_StrictRequest):
    parameter_id: uuid.UUID | None = None
    reference_value: str | None = None
    min_acceptable: str | None = None
    max_acceptable: str | None = None
    warning_threshold: str | None = None
    rejection_threshold: str | None = None
    required: bool | None = None
    deduction_policy_id: uuid.UUID | None = None


class QualityRequirementResponse(BaseModel):
    id: uuid.UUID
    specification_id: uuid.UUID
    sequence_no: int
    parameter_id: uuid.UUID
    parameter_code: str
    parameter_name: str
    parameter_min_value: str
    parameter_max_value: str
    parameter_decimal_places: int
    reference_value: str | None
    min_acceptable: str | None
    max_acceptable: str | None
    warning_threshold: str | None
    rejection_threshold: str | None
    required: bool
    deduction_policy_id: uuid.UUID | None
    deduction_policy_code: str | None
    deduction_policy_version: int | None
    created_at: datetime
    updated_at: datetime


class QualitySpecificationCreateRequest(_StrictRequest):
    code: str = Field(min_length=1, max_length=40)
    effective_from: date
    effective_to: date | None = None
    branch_id: uuid.UUID | None = None
    description: str | None = None
    contract_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    packaging_policy_id: uuid.UUID | None = None
    requirements: list[QualityRequirementCreateRequest] = []


class QualitySpecificationUpdateRequest(_StrictRequest):
    branch_id: uuid.UUID | None = None
    description: str | None = None
    contract_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    packaging_policy_id: uuid.UUID | None = None


class QualitySpecificationResponse(BaseModel):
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
    requirement_count: int


class QualitySpecificationDetailResponse(BaseModel):
    specification: QualitySpecificationResponse
    requirements: list[QualityRequirementResponse] = []


class RequiredReasonRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)


class QualityInspectionCreateRequest(_StrictRequest):
    weighbridge_ticket_id: uuid.UUID
    specification_id: uuid.UUID | None = None
    inspection_date: date | None = None
    inspected_at: datetime | None = None
    inspection_method: str | None = Field(default=None, max_length=64)
    supplier_party_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    product_variant_id: uuid.UUID | None = None


class QualitySampleCreateRequest(_StrictRequest):
    collected_at: datetime | None = None
    notes: str | None = None


class DesignateSampleRequest(_StrictRequest):
    sample_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=2000)


class QualityObservationCreateRequest(_StrictRequest):
    sample_id: uuid.UUID
    parameter_id: uuid.UUID
    value: str
    measured_at: datetime | None = None
    measurement_method: str | None = Field(default=None, max_length=64)


class QualityObservationCorrectRequest(_StrictRequest):
    value: str
    reason: str = Field(min_length=1, max_length=2000)
    measured_at: datetime | None = None
    measurement_method: str | None = Field(default=None, max_length=64)


class QualityEvaluateRequest(_StrictRequest):
    packaging_quantity: int | None = Field(default=None, ge=1, le=1_000_000)
    expected_version: int | None = None


class QualitySubmitReviewRequest(_StrictRequest):
    expected_version: int | None = None


class QualityFinalizeDecisionRequest(_StrictRequest):
    outcome: str
    reason: str | None = Field(default=None, max_length=2000)
    override_reason: str | None = Field(default=None, max_length=2000)
    expected_version: int | None = None


class QualityReinspectRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)
    specification_id: uuid.UUID | None = None


class QualityVoidInspectionRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)


class QualityInspectionResponse(BaseModel):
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


class QualitySampleResponse(BaseModel):
    id: uuid.UUID
    inspection_id: uuid.UUID
    sequence_no: int
    collected_at: datetime
    collected_by_id: uuid.UUID
    notes: str | None
    created_at: datetime


class QualityObservationResponse(BaseModel):
    id: uuid.UUID
    inspection_id: uuid.UUID
    sample_id: uuid.UUID
    parameter_id: uuid.UUID
    parameter_code: str
    parameter_name: str
    sequence_no: int
    observed_value: str
    measurement_method: str | None
    is_active: bool
    supersedes_observation_id: uuid.UUID | None
    correction_reason: str | None
    measured_at: datetime
    recorded_at: datetime
    recorded_by_id: uuid.UUID


class QualityEvaluationDeductionResponse(BaseModel):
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
    basis_quantity: str
    unrounded_amount: str
    deduction_amount: str
    explanation: str
    affects: str


class QualityEvaluationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    inspection_id: uuid.UUID
    sequence_no: int
    specification_id: uuid.UUID
    physical_net_load: str
    physical_net_load_unit_code: str
    total_deduction: str
    quality_adjusted_quantity: str
    recommendation: str
    mandatory_rejection: bool
    warnings: list[str]
    calculation_version: str
    inputs: dict[str, object]
    specification_snapshot: dict[str, object]
    calculated_at: datetime
    calculated_by_id: uuid.UUID


class QualityEvaluationDetailResponse(BaseModel):
    evaluation: QualityEvaluationResponse
    deduction_lines: list[QualityEvaluationDeductionResponse] = []


class QualityDecisionResponse(BaseModel):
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


class QualityInspectionDetailResponse(BaseModel):
    inspection: QualityInspectionResponse
    samples: list[QualitySampleResponse] = []
    observations: list[QualityObservationResponse] = []
    current_evaluation: QualityEvaluationResponse | None
    decision: QualityDecisionResponse | None


# --- P3.4: purchase receipt schemas ----------------------------------------


class PurchaseReceiptCreateRequest(_StrictRequest):
    quality_inspection_id: uuid.UUID
    warehouse_id: uuid.UUID
    location_id: uuid.UUID
    receipt_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class PurchaseReceiptUpdateRequest(_StrictRequest):
    warehouse_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    receipt_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class PurchaseReceiptMovementResponse(BaseModel):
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


class PurchaseReceiptResponse(BaseModel):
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
    lot_code: str | None = None
    inventory_movements: list[PurchaseReceiptMovementResponse] = []
    source_ticket_status: str | None = None
    quality_decision_authoritative: bool | None = None
    source_evidence_valid: bool = False


# --- P3.5: procurement reconciliation and settlement preparation ---


class ReconciliationCreateRequest(_StrictRequest):
    scope_type: str = Field(min_length=1, max_length=24)
    purchase_order_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    reconciliation_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ReconciliationDiscrepancyResolveRequest(_StrictRequest):
    reason: str = Field(min_length=1, max_length=2000)
    evidence_reference: str | None = Field(default=None, max_length=255)


class SettlementPreparationCreateRequest(_StrictRequest):
    notes: str | None = Field(default=None, max_length=2000)


class ReconciliationResponse(BaseModel):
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


class ReconciliationCalculationResponse(BaseModel):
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


class ReconciliationLineDiscrepancySummaryResponse(BaseModel):
    total_count: int
    open_count: int
    resolved_count: int
    superseded_count: int
    open_blocking_count: int
    open_warning_count: int
    open_info_count: int
    discrepancy_ids: list[uuid.UUID]


class ReconciliationLineResponse(BaseModel):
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
    discrepancy_summary: ReconciliationLineDiscrepancySummaryResponse


class ReconciliationReceiptResponse(BaseModel):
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


class ReconciliationAdjustmentResponse(BaseModel):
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


class ReconciliationDiscrepancyResponse(BaseModel):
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


class SettlementPreparationResponse(BaseModel):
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


class ReconciliationBreakdownResponse(BaseModel):
    reconciliation: ReconciliationResponse
    calculation: ReconciliationCalculationResponse
    lines: list[ReconciliationLineResponse]
    receipts: list[ReconciliationReceiptResponse]
    adjustments: list[ReconciliationAdjustmentResponse]
    discrepancies: list[ReconciliationDiscrepancyResponse]
    settlement_preparations: list[SettlementPreparationResponse]


class SupplierReconciliationCurrencySummaryResponse(BaseModel):
    currency: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    actual_payments_amount: Decimal | None
    actual_payments_status: str


class SupplierContractSummaryResponse(BaseModel):
    contract_id: uuid.UUID
    branch_id: uuid.UUID
    currency: str
    draft_reconciliation_count: int
    draft_reconciliation_amount: Decimal
    approved_reconciliation_count: int
    approved_reconciliation_amount: Decimal
    prepared_settlement_count: int
    prepared_settlement_amount: Decimal
    reconciliation_ids: list[uuid.UUID]
    settlement_preparation_ids: list[uuid.UUID]


class SupplierPurchaseOrderSummaryResponse(BaseModel):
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
    reconciliation_ids: list[uuid.UUID]
    settlement_preparation_ids: list[uuid.UUID]


class SupplierReconciliationItemResponse(BaseModel):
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
    settlement_preparation_ids: list[uuid.UUID]
    contract_line_ids: list[uuid.UUID]
    purchase_order_line_ids: list[uuid.UUID]
    receipt_ids: list[uuid.UUID]
    gate_entry_ids: list[uuid.UUID]
    weighbridge_ticket_ids: list[uuid.UUID]
    quality_inspection_ids: list[uuid.UUID]
    quality_decision_ids: list[uuid.UUID]
    quality_evaluation_ids: list[uuid.UUID]
    specification_ids: list[uuid.UUID]
    discrepancy_ids: list[uuid.UUID]


class SupplierSettlementPreparationItemResponse(BaseModel):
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


class SupplierReconciliationSummaryResponse(BaseModel):
    supplier_party_id: uuid.UUID
    branch_id: uuid.UUID | None
    currencies: list[SupplierReconciliationCurrencySummaryResponse]
    contracts: list[SupplierContractSummaryResponse]
    purchase_orders: list[SupplierPurchaseOrderSummaryResponse]
    reconciliations: list[SupplierReconciliationItemResponse]
    settlement_preparations: list[SupplierSettlementPreparationItemResponse]
    actual_payments_amount: Decimal | None
    actual_payments_status: str


class ContractReconciliationLineSummaryResponse(BaseModel):
    contract_line_id: uuid.UUID | None
    purchase_order_line_ids: list[uuid.UUID]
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
    reconciliation_ids: list[uuid.UUID]
    open_blocking_discrepancy_count: int
    open_warning_discrepancy_count: int


class ContractReconciliationItemResponse(BaseModel):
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
    settlement_preparation_ids: list[uuid.UUID]


class ContractReconciliationDiscrepancySummaryResponse(BaseModel):
    total_count: int
    open_count: int
    resolved_count: int
    superseded_count: int
    open_blocking_count: int
    open_warning_count: int
    open_info_count: int


class ContractReconciliationSummaryResponse(BaseModel):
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
    actual_payments_amount: Decimal | None
    actual_payments_status: str
    lines: list[ContractReconciliationLineSummaryResponse]
    reconciliations: list[ContractReconciliationItemResponse]
    discrepancies: ContractReconciliationDiscrepancySummaryResponse
    settlement_preparation_ids: list[uuid.UUID]
