"""Procurement domain error taxonomy (P0.2 D10). Pure subclasses of AppError.

Foreign resources are indistinguishable from missing resources; all error codes
are stable machine strings under the `procurement.*` namespace.
"""

from __future__ import annotations

from pyrb.platform.errors import AppError


class ContractNotFoundError(AppError):
    status_code = 404
    code = "procurement.contract_not_found"
    title = "Contract Not Found"
    safe_detail = "The procurement contract does not exist in this organization."


class ContractLineNotFoundError(AppError):
    status_code = 404
    code = "procurement.contract_line_not_found"
    title = "Contract Line Not Found"
    safe_detail = "The contract line does not exist on this contract."


class PurchaseOrderNotFoundError(AppError):
    status_code = 404
    code = "procurement.purchase_order_not_found"
    title = "Purchase Order Not Found"
    safe_detail = "The purchase order does not exist in this organization."


class PurchaseOrderLineNotFoundError(AppError):
    status_code = 404
    code = "procurement.purchase_order_line_not_found"
    title = "Purchase Order Line Not Found"
    safe_detail = "The purchase order line does not exist on this purchase order."


class ProcurementInvalidError(AppError):
    status_code = 422
    code = "procurement.invalid"
    title = "Invalid Procurement Document"
    safe_detail = "The procurement document fields do not satisfy the validation rules."


class SupplierNotEligibleError(AppError):
    status_code = 422
    code = "procurement.supplier_not_eligible"
    title = "Supplier Not Eligible"
    safe_detail = (
        "The supplier must be an active party in this organization with an active supplier role."
    )


class ProductNotEligibleError(AppError):
    status_code = 422
    code = "procurement.product_not_eligible"
    title = "Product Not Eligible"
    safe_detail = "The product must be an active goods product in this organization."


class UnitIncompatibleError(AppError):
    status_code = 422
    code = "procurement.unit_incompatible"
    title = "Incompatible Unit"
    safe_detail = (
        "The quantity unit and price basis unit must be active and share one measurement dimension."
    )


class QuantityInvalidError(AppError):
    status_code = 422
    code = "procurement.quantity_invalid"
    title = "Invalid Quantity"
    safe_detail = "Quantities must be finite positive decimals with at most 3 decimal places."


class PriceInvalidError(AppError):
    status_code = 422
    code = "procurement.price_invalid"
    title = "Invalid Price"
    safe_detail = "Unit prices must be finite positive decimals with at most 6 decimal places."


class BranchUnavailableError(AppError):
    status_code = 422
    code = "procurement.branch_unavailable"
    title = "Branch Unavailable"
    safe_detail = "The branch must be active and belong to this organization."


class InvalidTransitionError(AppError):
    status_code = 409
    code = "procurement.invalid_transition"
    title = "Invalid Document Transition"
    safe_detail = "The requested lifecycle transition is not permitted from the current status."


class ContractExpiredError(AppError):
    status_code = 409
    code = "procurement.contract_expired"
    title = "Contract Not Available"
    safe_detail = (
        "The contract is not approved or its effective/expiry window does not cover the order date."
    )


class InsufficientAllocationError(AppError):
    status_code = 409
    code = "procurement.insufficient_allocation"
    title = "Insufficient Contract Allocation"
    safe_detail = "The purchase order exceeds the contract line's remaining commercial allocation."


class VersionConflictError(AppError):
    status_code = 409
    code = "procurement.version_conflict"
    title = "Document Version Conflict"
    safe_detail = "The document was modified concurrently; refresh and retry."


class DuplicateReferenceError(AppError):
    status_code = 409
    code = "procurement.duplicate_reference"
    title = "Duplicate Document Reference"
    safe_detail = "A procurement document with that external reference already exists."


class IdempotencyConflictError(AppError):
    status_code = 409
    code = "procurement.idempotency_conflict"
    title = "Idempotency Key Conflict"
    safe_detail = "The idempotency key was already used with a different request payload."


class ContractInUseByReceiptsError(AppError):
    status_code = 409
    code = "procurement.contract_in_use_by_receipts"
    title = "Contract Has Posted Receipts"
    safe_detail = (
        "The contract has posted purchase receipts and cannot be cancelled until they are reversed."
    )


class PurchaseOrderInUseError(AppError):
    status_code = 409
    code = "procurement.purchase_order_in_use"
    title = "Purchase Order Has Posted Receipts"
    safe_detail = (
        "The purchase order has posted purchase receipts and cannot be cancelled "
        "until they are reversed."
    )


class ContractInUseError(AppError):
    status_code = 409
    code = "procurement.contract_in_use"
    title = "Contract In Use"
    safe_detail = "The contract has active purchase orders consuming its allocation."


class AmendmentInvalidError(AppError):
    status_code = 409
    code = "procurement.amendment_invalid"
    title = "Amendment Not Permitted"
    safe_detail = "The proposed amendment is not permitted for the current contract state."


# --- P3.2: gate entry and weighbridge operations ---


class GateEntryNotFoundError(AppError):
    status_code = 404
    code = "procurement.gate_entry_not_found"
    title = "Gate Entry Not Found"
    safe_detail = "The gate entry does not exist in this organization."


class WeighbridgeStationNotFoundError(AppError):
    status_code = 404
    code = "procurement.weighbridge_station_not_found"
    title = "Weighbridge Station Not Found"
    safe_detail = "The weighbridge station does not exist in this organization."


class WeighbridgeTicketNotFoundError(AppError):
    status_code = 404
    code = "procurement.weighbridge_ticket_not_found"
    title = "Weighbridge Ticket Not Found"
    safe_detail = "The weighbridge ticket does not exist in this organization."


class InvalidVehicleError(AppError):
    status_code = 422
    code = "procurement.vehicle_invalid"
    title = "Invalid Vehicle Registration"
    safe_detail = (
        "Vehicle registration must contain letters or digits and be at most "
        "32 displayed characters."
    )


class StationUnavailableError(AppError):
    status_code = 422
    code = "procurement.station_unavailable"
    title = "Weighbridge Station Unavailable"
    safe_detail = "The weighbridge station must be active and belong to this organization."


class StationBranchMismatchError(AppError):
    status_code = 422
    code = "procurement.station_branch_mismatch"
    title = "Station Branch Mismatch"
    safe_detail = "The weighbridge station must belong to the same branch as the ticket."


class ProcurementReferenceInvalidError(AppError):
    status_code = 422
    code = "procurement.reference_invalid"
    title = "Invalid Procurement Reference"
    safe_detail = (
        "Supplier, contract, purchase order, line, and product references must be "
        "consistent and belong to the same organization and branch."
    )


class CommitmentNotEligibleError(AppError):
    status_code = 409
    code = "procurement.commitment_not_eligible"
    title = "Procurement Commitment Not Eligible"
    safe_detail = (
        "Referenced contracts must be approved and purchase orders must be approved "
        "or issued and not cancelled."
    )


class WeightInvalidError(AppError):
    status_code = 422
    code = "procurement.weight_invalid"
    title = "Invalid Weight"
    safe_detail = (
        "Measurement weights must be finite positive decimals with at most 3 "
        "decimal places and below the supported numeric envelope."
    )


class MeasurementUnitIncompatibleError(AppError):
    status_code = 422
    code = "procurement.measurement_unit_incompatible"
    title = "Incompatible Measurement Unit"
    safe_detail = "Measurements require an active mass-dimension unit of measure."


class MeasurementRoleConflictError(AppError):
    status_code = 409
    code = "procurement.measurement_role_conflict"
    title = "Measurement Role Conflict"
    safe_detail = (
        "An active measurement already occupies this role; use controlled reweigh to supersede it."
    )


class MeasurementMissingError(AppError):
    status_code = 409
    code = "procurement.measurement_missing"
    title = "Measurement Missing"
    safe_detail = "Finalization requires one active loaded and one active empty measurement."


class MeasurementSequenceInvalidError(AppError):
    status_code = 422
    code = "procurement.measurement_sequence_invalid"
    title = "Invalid Measurement Sequence"
    safe_detail = (
        "The measurement timestamp must not be in the future, must fall within "
        "the visit window, and a reweigh must not precede the measurement it "
        "supersedes."
    )


class InvalidMeasurementPairError(AppError):
    status_code = 422
    code = "procurement.invalid_measurement_pair"
    title = "Invalid Measurement Pair"
    safe_detail = "Loaded weight must be strictly greater than empty weight."


class TicketFinalizedError(AppError):
    status_code = 409
    code = "procurement.ticket_already_finalized"
    title = "Ticket Already Finalized"
    safe_detail = "A finalized ticket cannot be modified by ordinary operations."


class TicketVoidedError(AppError):
    status_code = 409
    code = "procurement.ticket_voided"
    title = "Ticket Voided"
    safe_detail = "A voided ticket cannot be finalized, reweighed, or otherwise reused."


class VehicleVisitConflictError(AppError):
    status_code = 409
    code = "procurement.vehicle_visit_conflict"
    title = "Active Vehicle Visit Exists"
    safe_detail = (
        "An active gate entry already exists for this vehicle in the branch; "
        "depart or cancel it before registering another visit."
    )


class ActiveTicketConflictError(AppError):
    status_code = 409
    code = "procurement.active_ticket_conflict"
    title = "Active Ticket Exists"
    safe_detail = "The gate entry already has a non-voided weighbridge ticket."


class DuplicateStationCodeError(AppError):
    status_code = 409
    code = "procurement.duplicate_station_code"
    title = "Duplicate Weighbridge Station Code"
    safe_detail = "A weighbridge station with that code already exists in this organization."


class MeasurementNotFoundError(AppError):
    status_code = 409
    code = "procurement.measurement_not_found"
    title = "Active Measurement Not Found"
    safe_detail = "No active measurement exists for this role to correct or reweigh."


class TicketReplacementNotAllowedError(AppError):
    status_code = 409
    code = "procurement.ticket_replacement_not_allowed"
    title = "Replacement Ticket Not Allowed"
    safe_detail = (
        "A replacement ticket requires a voided source ticket with no existing "
        "replacement and an active on-site visit."
    )


# --- P3.3: quality inspection and procurement deductions ---


class QualityParameterNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_parameter_not_found"
    title = "Quality Parameter Not Found"
    safe_detail = "The quality parameter does not exist in this organization."


class QualitySpecificationNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_specification_not_found"
    title = "Quality Specification Not Found"
    safe_detail = "The quality specification does not exist in this organization."


class DeductionPolicyNotFoundError(AppError):
    status_code = 404
    code = "procurement.deduction_policy_not_found"
    title = "Deduction Policy Not Found"
    safe_detail = "The deduction policy does not exist in this organization."


class QualityInspectionNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_inspection_not_found"
    title = "Quality Inspection Not Found"
    safe_detail = "The quality inspection does not exist in this organization."


class QualitySampleNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_sample_not_found"
    title = "Quality Sample Not Found"
    safe_detail = "The quality sample does not exist on this inspection."


class QualityObservationNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_observation_not_found"
    title = "Quality Observation Not Found"
    safe_detail = "The quality observation does not exist on this inspection."


class QualityEvaluationNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_evaluation_not_found"
    title = "Quality Evaluation Not Found"
    safe_detail = "The quality evaluation does not exist for this inspection."


class QualityDecisionNotFoundError(AppError):
    status_code = 404
    code = "procurement.quality_decision_not_found"
    title = "Quality Decision Not Found"
    safe_detail = "No quality decision has been recorded for this inspection."


class QualityParameterInvalidError(AppError):
    status_code = 422
    code = "procurement.quality_parameter_invalid"
    title = "Invalid Quality Parameter"
    safe_detail = "The quality parameter definition does not satisfy validation rules."


class QualityParameterInUseError(AppError):
    status_code = 409
    code = "procurement.quality_parameter_in_use"
    title = "Quality Parameter In Use"
    safe_detail = (
        "The quality parameter is referenced by a non-retired quality specification "
        "and cannot be deactivated."
    )


class DuplicateQualityParameterError(AppError):
    status_code = 409
    code = "procurement.duplicate_quality_parameter"
    title = "Duplicate Quality Parameter"
    safe_detail = "A quality parameter with that code already exists in this organization."


class QualitySpecificationInvalidError(AppError):
    status_code = 422
    code = "procurement.quality_specification_invalid"
    title = "Invalid Quality Specification"
    safe_detail = "The quality specification or its requirements do not satisfy validation rules."


class DuplicateQualitySpecificationError(AppError):
    status_code = 409
    code = "procurement.duplicate_quality_specification"
    title = "Duplicate Quality Specification"
    safe_detail = "A quality specification with that code and version already exists."


class QualitySpecificationNotEligibleError(AppError):
    status_code = 409
    code = "procurement.quality_specification_not_eligible"
    title = "Quality Specification Not Eligible"
    safe_detail = (
        "The quality specification must be active, effective for the inspection date, "
        "and compatible with the branch, contract, and product."
    )


class DeductionPolicyInvalidError(AppError):
    status_code = 422
    code = "procurement.deduction_policy_invalid"
    title = "Invalid Deduction Policy"
    safe_detail = "The deduction policy definition does not satisfy validation rules."


class DuplicateDeductionPolicyError(AppError):
    status_code = 409
    code = "procurement.duplicate_deduction_policy"
    title = "Duplicate Deduction Policy"
    safe_detail = "A deduction policy with that code and version already exists."


class DeductionPolicyNotEligibleError(AppError):
    status_code = 409
    code = "procurement.deduction_policy_not_eligible"
    title = "Deduction Policy Not Eligible"
    safe_detail = (
        "The deduction policy version must be approved and active for the applicable date."
    )


class DeductionPolicyInUseError(AppError):
    status_code = 409
    code = "procurement.deduction_policy_in_use"
    title = "Deduction Policy In Use"
    safe_detail = (
        "The deduction policy version is referenced by a non-retired quality specification."
    )


class QualityDocumentNotDraftError(AppError):
    status_code = 409
    code = "procurement.quality_document_not_draft"
    title = "Quality Document Not Draft"
    safe_detail = "Only a draft quality document can be modified."


class InvalidPercentageError(AppError):
    status_code = 422
    code = "procurement.invalid_percentage"
    title = "Invalid Percentage Value"
    safe_detail = (
        "Quality percentages must be finite decimals between 0 and 100 with at most "
        "six decimal places, expressed as percentage points."
    )


class UnsupportedCalculationStrategyError(AppError):
    status_code = 422
    code = "procurement.unsupported_calculation_strategy"
    title = "Unsupported Calculation Strategy"
    safe_detail = "The requested deduction policy type or basis is not supported."


class IneligibleTicketError(AppError):
    status_code = 409
    code = "procurement.ticket_not_eligible"
    title = "Weighbridge Ticket Not Eligible"
    safe_detail = (
        "A quality inspection requires a finalized, non-voided weighbridge ticket with "
        "an active authoritative measurement pair and positive physical net load."
    )


class MissingRequiredObservationError(AppError):
    status_code = 422
    code = "procurement.missing_required_observation"
    title = "Required Observation Missing"
    safe_detail = (
        "One or more required quality observations or evaluation inputs are missing; "
        "missing values are never treated as zero."
    )


class ConflictingObservationError(AppError):
    status_code = 409
    code = "procurement.conflicting_observation"
    title = "Conflicting Quality Observations"
    safe_detail = (
        "Multiple active observations exist for a parameter; designate an authoritative "
        "sample or correct the observations before evaluation."
    )


class MissingQualitySpecificationError(AppError):
    status_code = 409
    code = "procurement.missing_quality_specification"
    title = "Quality Specification Missing"
    safe_detail = "No eligible approved quality specification could be resolved for this delivery."


class AmbiguousQualityPolicyError(AppError):
    status_code = 409
    code = "procurement.ambiguous_quality_policy"
    title = "Ambiguous Quality Policy"
    safe_detail = (
        "Multiple quality specifications or deduction policies have equal precedence; "
        "resolve the ambiguity before evaluation."
    )


class ActiveInspectionConflictError(AppError):
    status_code = 409
    code = "procurement.active_inspection_conflict"
    title = "Active Inspection Exists"
    safe_detail = (
        "The weighbridge ticket already has a non-superseded, non-voided quality inspection."
    )


class ActiveObservationConflictError(AppError):
    status_code = 409
    code = "procurement.observation_conflict"
    title = "Active Observation Exists"
    safe_detail = (
        "An active observation already exists for this sample and parameter; use "
        "controlled correction to supersede it."
    )


class InvalidDeductionBasisError(AppError):
    status_code = 422
    code = "procurement.invalid_deduction_basis"
    title = "Invalid Deduction Basis"
    safe_detail = "The deduction basis or packaging evidence is invalid for this policy."


class DuplicateDeductionError(AppError):
    status_code = 409
    code = "procurement.duplicate_deduction"
    title = "Duplicate Deduction"
    safe_detail = "The same deduction rule cannot be applied more than once in one evaluation."


class DeductionExceedsBasisError(AppError):
    status_code = 422
    code = "procurement.deduction_exceeds_basis"
    title = "Deduction Exceeds Basis"
    safe_detail = "A deduction amount exceeds its permitted calculation basis."


class NegativeAdjustedQuantityError(AppError):
    status_code = 422
    code = "procurement.negative_adjusted_quantity"
    title = "Negative Adjusted Quantity"
    safe_detail = "Combined deductions cannot exceed the physical net load."


class QualityInspectionFinalizedError(AppError):
    status_code = 409
    code = "procurement.inspection_already_finalized"
    title = "Quality Inspection Finalized"
    safe_detail = "A finalized quality inspection cannot be modified by ordinary operations."


class QualityInspectionVoidedError(AppError):
    status_code = 409
    code = "procurement.inspection_voided"
    title = "Quality Inspection Voided"
    safe_detail = "A voided quality inspection cannot be evaluated or finalized."


class QualityInspectionSupersededError(AppError):
    status_code = 409
    code = "procurement.inspection_superseded"
    title = "Quality Inspection Superseded"
    safe_detail = "A superseded quality inspection is historical evidence only."


class QualityEvaluationMissingError(AppError):
    status_code = 409
    code = "procurement.evaluation_missing"
    title = "Quality Evaluation Missing"
    safe_detail = "A current evaluation is required before a decision can be finalized."


class QualityEvaluationStaleError(AppError):
    status_code = 409
    code = "procurement.evaluation_stale"
    title = "Quality Evaluation Stale"
    safe_detail = (
        "The current observations or ticket evidence no longer match the evaluation; "
        "request a new evaluation before finalizing."
    )


class ConflictingQualityDecisionError(AppError):
    status_code = 409
    code = "procurement.conflicting_authoritative_decision"
    title = "Conflicting Quality Decision"
    safe_detail = "Only one authoritative quality decision may exist for a weighbridge ticket."


class OverrideNotAuthorizedError(AppError):
    status_code = 422
    code = "procurement.override_not_authorized"
    title = "Override Not Authorized"
    safe_detail = (
        "An override or conditional acceptance requires the override capability and a "
        "documented justification."
    )


class UnsupportedProductAllocationError(AppError):
    status_code = 409
    code = "procurement.multi_product_allocation_unsupported"
    title = "Unsupported Multi-Product Allocation"
    safe_detail = (
        "The visit references multiple products without an explicit allocation basis; "
        "quality evaluation cannot apply the truckload independently to each product."
    )


# --- P3.4: paddy receiving and purchase receipts ---


class PurchaseReceiptNotFoundError(AppError):
    status_code = 404
    code = "procurement.purchase_receipt_not_found"
    title = "Purchase Receipt Not Found"
    safe_detail = "The purchase receipt does not exist in this organization."


class PurchaseReceiptInvalidError(AppError):
    status_code = 422
    code = "procurement.purchase_receipt_invalid"
    title = "Invalid Purchase Receipt"
    safe_detail = "The purchase receipt fields do not satisfy validation rules."


class ReceiptCommitmentRequiredError(AppError):
    status_code = 422
    code = "procurement.receipt_commitment_required"
    title = "Procurement Commitment Required"
    safe_detail = (
        "A purchase receipt requires a contract or an approved/issued purchase order commitment."
    )


class ReceiptCommitmentNotEligibleError(AppError):
    status_code = 409
    code = "procurement.receipt_commitment_not_eligible"
    title = "Procurement Commitment Not Eligible"
    safe_detail = (
        "The receipt's procurement commitment is not approved/issued, has been "
        "cancelled, or does not match the delivery references."
    )


class ReceiptSourceNotEligibleError(AppError):
    status_code = 409
    code = "procurement.receipt_source_not_eligible"
    title = "Receiving Source Not Eligible"
    safe_detail = "The gate entry or weighbridge evidence is not eligible for receiving."


class ReceiptQualityNotEligibleError(AppError):
    status_code = 409
    code = "procurement.receipt_quality_not_eligible"
    title = "Quality Decision Not Eligible"
    safe_detail = (
        "Receiving requires a finalized inspection with an authoritative accepted "
        "or explicitly approved conditionally accepted decision."
    )


class ReceiptDuplicateError(AppError):
    status_code = 409
    code = "procurement.receipt_duplicate"
    title = "Duplicate Purchase Receipt"
    safe_detail = (
        "An active purchase receipt already exists for this weighbridge ticket or quality decision."
    )


class ReceiptOverQuantityError(AppError):
    status_code = 409
    code = "procurement.receipt_exceeds_remaining"
    title = "Receipt Exceeds Remaining Receivable Quantity"
    safe_detail = (
        "The received physical quantity exceeds the remaining quantity allowed by "
        "the procurement commitment or approved tolerance."
    )


class ReceiptWarehouseInvalidError(AppError):
    status_code = 422
    code = "procurement.receipt_warehouse_invalid"
    title = "Invalid Receipt Warehouse"
    safe_detail = (
        "The destination warehouse must be active and belong to the delivery branch "
        "and organization."
    )


class ReceiptLocationInvalidError(AppError):
    status_code = 422
    code = "procurement.receipt_location_invalid"
    title = "Invalid Receipt Location"
    safe_detail = (
        "The destination storage location must be active, effective-active, belong "
        "to the selected warehouse, hold material, and accept receiving."
    )


class ReceiptLineAmbiguousError(AppError):
    status_code = 409
    code = "procurement.receipt_line_ambiguous"
    title = "Ambiguous Procurement Line"
    safe_detail = (
        "Multiple procurement lines match the delivery product; a single line cannot "
        "be resolved deterministically."
    )


class ReceiptUnitIncompatibleError(AppError):
    status_code = 422
    code = "procurement.receipt_unit_incompatible"
    title = "Incompatible Receipt Unit"
    safe_detail = (
        "The procurement line unit must be an active mass-dimension unit compatible "
        "with canonical KG weighing."
    )


class ReceiptNotDraftError(AppError):
    status_code = 409
    code = "procurement.receipt_not_draft"
    title = "Purchase Receipt Not Draft"
    safe_detail = "Only a draft purchase receipt can be edited, posted, or cancelled."


class ReceiptNotPostedError(AppError):
    status_code = 409
    code = "procurement.receipt_not_posted"
    title = "Purchase Receipt Not Posted"
    safe_detail = "Only a posted purchase receipt can be reversed."


class ReceiptReversalNotAllowedError(AppError):
    status_code = 409
    code = "procurement.receipt_reversal_not_allowed"
    title = "Receipt Reversal Not Allowed"
    safe_detail = (
        "The posted receipt cannot be reversed because its inventory is no longer "
        "available or is reserved by downstream stock activity."
    )


# --- P3.5: procurement reconciliation and settlement preparation ---


class ReconciliationNotFoundError(AppError):
    status_code = 404
    code = "procurement.reconciliation_not_found"
    title = "Reconciliation Not Found"
    safe_detail = "The procurement reconciliation does not exist in this organization."


class ReconciliationDiscrepancyNotFoundError(AppError):
    status_code = 404
    code = "procurement.reconciliation_discrepancy_not_found"
    title = "Reconciliation Discrepancy Not Found"
    safe_detail = "The reconciliation discrepancy does not exist in this organization."


class SettlementPreparationNotFoundError(AppError):
    status_code = 404
    code = "procurement.settlement_preparation_not_found"
    title = "Settlement Preparation Not Found"
    safe_detail = "The settlement preparation record does not exist in this organization."


class ReconciliationInvalidError(AppError):
    status_code = 422
    code = "procurement.reconciliation_invalid"
    title = "Invalid Reconciliation"
    safe_detail = "The reconciliation fields or target scope do not satisfy validation rules."


class ReconciliationCommitmentNotEligibleError(AppError):
    status_code = 409
    code = "procurement.reconciliation_commitment_not_eligible"
    title = "Commitment Not Eligible For Reconciliation"
    safe_detail = (
        "The procurement commitment status, branch, supplier, or currency is not "
        "eligible for reconciliation."
    )


class ReconciliationNoPostedReceiptsError(AppError):
    status_code = 409
    code = "procurement.reconciliation_no_posted_receipts"
    title = "No Posted Receipts"
    safe_detail = "The commitment scope has no eligible posted purchase receipts."


class ReconciliationNotEditableError(AppError):
    status_code = 409
    code = "procurement.reconciliation_not_editable"
    title = "Reconciliation Not Editable"
    safe_detail = "The reconciliation cannot be modified in its current lifecycle state."


class ReconciliationNotCalculatedError(AppError):
    status_code = 409
    code = "procurement.reconciliation_not_calculated"
    title = "Reconciliation Not Calculated"
    safe_detail = "The reconciliation has no calculation snapshot available."


class ReconciliationStaleError(AppError):
    status_code = 409
    code = "procurement.reconciliation_stale"
    title = "Reconciliation Stale"
    safe_detail = "Source evidence changed after this calculation; recalculate before approval."


class ReconciliationPricingInvalidError(AppError):
    status_code = 422
    code = "procurement.reconciliation_invalid_pricing"
    title = "Invalid Reconciliation Pricing"
    safe_detail = (
        "The procurement line pricing terms, currency, or unit conversion cannot "
        "produce a valid payable amount."
    )


class ReconciliationCalculationInvalidError(AppError):
    status_code = 422
    code = "procurement.reconciliation_calculation_invalid"
    title = "Invalid Reconciliation Calculation"
    safe_detail = "The source evidence cannot be reconciled without violating quantity invariants."


class UnresolvedBlockingDiscrepancyError(AppError):
    status_code = 409
    code = "procurement.reconciliation_unresolved_discrepancy"
    title = "Unresolved Blocking Discrepancy"
    safe_detail = "Blocking reconciliation discrepancies must be resolved before approval."


class DiscrepancyAlreadyResolvedError(AppError):
    status_code = 409
    code = "procurement.discrepancy_already_resolved"
    title = "Discrepancy Already Resolved"
    safe_detail = "The reconciliation discrepancy is no longer open."


class DiscrepancyNotResolvableError(AppError):
    status_code = 409
    code = "procurement.discrepancy_not_resolvable"
    title = "Discrepancy Not Resolvable"
    safe_detail = (
        "Only open discrepancies on the current calculation of a calculated "
        "reconciliation can be resolved."
    )


class SettlementReconciliationNotApprovedError(AppError):
    status_code = 409
    code = "procurement.settlement_reconciliation_not_approved"
    title = "Reconciliation Not Approved"
    safe_detail = "Settlement preparation requires an approved reconciliation snapshot."


class DuplicateSettlementPreparationError(AppError):
    status_code = 409
    code = "procurement.duplicate_settlement_preparation"
    title = "Duplicate Settlement Preparation"
    safe_detail = (
        "An active settlement preparation already exists for this reconciliation "
        "scope; cancel it before preparing another."
    )


class SettlementPreparationNotCancellableError(AppError):
    status_code = 409
    code = "procurement.settlement_preparation_not_cancellable"
    title = "Settlement Preparation Not Cancellable"
    safe_detail = "Only an active prepared settlement record can be cancelled."


class ReconciliationSupersedeNotAllowedError(AppError):
    status_code = 409
    code = "procurement.reconciliation_supersede_not_allowed"
    title = "Reconciliation Supersede Not Allowed"
    safe_detail = "Only an approved reconciliation can be superseded."


class ReconciliationDuplicateError(AppError):
    status_code = 409
    code = "procurement.reconciliation_duplicate"
    title = "Active Reconciliation Exists"
    safe_detail = "An active reconciliation already exists for this procurement commitment scope."


class ReconciliationSupplierNotFoundError(AppError):
    status_code = 404
    code = "procurement.reconciliation_supplier_not_found"
    title = "Supplier Not Found"
    safe_detail = "The supplier does not exist in this organization."


class DiscrepancyRequiresUpstreamCorrectionError(AppError):
    status_code = 409
    code = "procurement.discrepancy_requires_upstream_correction"
    title = "Discrepancy Requires Upstream Correction"
    safe_detail = (
        "This discrepancy can only be cleared by correcting the authoritative "
        "upstream evidence and recalculating the reconciliation."
    )
