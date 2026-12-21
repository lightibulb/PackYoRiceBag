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
