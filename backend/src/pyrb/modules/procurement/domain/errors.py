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
