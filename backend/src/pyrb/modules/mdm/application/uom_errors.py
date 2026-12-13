"""P2.3 error taxonomy. Pure AppError subclasses; foreign = missing."""

from __future__ import annotations

from pyrb.platform.errors import AppError


class DimensionInvalidError(AppError):
    status_code = 422
    code = "mdm.dimension_invalid"
    title = "Invalid Dimension"
    safe_detail = "The measurement dimension is not in the controlled catalogue."


class UnitNotFoundError(AppError):
    status_code = 404
    code = "mdm.unit_not_found"
    title = "Unit Not Found"
    safe_detail = "The unit does not exist in this organization."


class UnitInvalidError(AppError):
    status_code = 422
    code = "mdm.unit_invalid"
    title = "Invalid Unit"
    safe_detail = "The unit fields do not satisfy the validation rules."


class UnitConflictError(AppError):
    status_code = 409
    code = "mdm.unit_conflict"
    title = "Unit Conflict"
    safe_detail = "A unit with that code already exists in this organization."


class UnitInactiveError(AppError):
    status_code = 409
    code = "mdm.unit_inactive"
    title = "Unit Inactive"
    safe_detail = "The unit is inactive and cannot be used or assigned."


class UnitCanonicalError(AppError):
    status_code = 409
    code = "mdm.unit_canonical"
    title = "Canonical Unit Protected"
    safe_detail = "Canonical units cannot be deactivated or redefined."


class UnitInUseError(AppError):
    status_code = 409
    code = "mdm.unit_in_use"
    title = "Unit In Use"
    safe_detail = "The unit is referenced by active product configuration."


class FactorInvalidError(AppError):
    status_code = 422
    code = "mdm.factor_invalid"
    title = "Invalid Conversion Factor"
    safe_detail = "Factors must be positive, finite, at most 12 decimal places, below 10^12."


class QuantityInvalidError(AppError):
    status_code = 422
    code = "mdm.quantity_invalid"
    title = "Invalid Quantity"
    safe_detail = "Quantities must be finite decimals, at most 12 decimal places, below 10^12."


class ConversionIncompatibleError(AppError):
    status_code = 422
    code = "mdm.conversion_incompatible"
    title = "Incompatible Dimensions"
    safe_detail = "Units of different measurement dimensions are not directly convertible."


class ConversionUnderflowError(AppError):
    status_code = 422
    code = "mdm.conversion_underflow"
    title = "Conversion Underflow"
    safe_detail = (
        "The result is nonzero but smaller than the representable scale; no silent truncation."
    )


class ConversionOverflowError(AppError):
    status_code = 422
    code = "mdm.conversion_overflow"
    title = "Conversion Overflow"
    safe_detail = "The result exceeds the supported numeric envelope."


class ProductUnitNotFoundError(AppError):
    status_code = 404
    code = "mdm.product_unit_not_found"
    title = "Product Unit Not Found"
    safe_detail = "The unit assignment does not exist for this product."


class ProductUnitConflictError(AppError):
    status_code = 409
    code = "mdm.product_unit_conflict"
    title = "Product Unit Conflict"
    safe_detail = "The unit assignment was modified concurrently; refresh and retry."


class ProductUnitInvalidError(AppError):
    status_code = 422
    code = "mdm.product_unit_invalid"
    title = "Invalid Product Unit"
    safe_detail = "The assignment violates the base-unit or dimension rules."


class ProductConversionNotFoundError(AppError):
    status_code = 404
    code = "mdm.product_conversion_not_found"
    title = "Product Conversion Not Found"
    safe_detail = "The packaging conversion does not exist for this product."


class ProductConversionConflictError(AppError):
    status_code = 409
    code = "mdm.product_conversion_conflict"
    title = "Product Conversion Conflict"
    safe_detail = "An active conversion for this unit pair already exists."


class ProductConversionInvalidError(AppError):
    status_code = 422
    code = "mdm.product_conversion_invalid"
    title = "Invalid Product Conversion"
    safe_detail = "The packaging conversion fields do not satisfy the validation rules."
