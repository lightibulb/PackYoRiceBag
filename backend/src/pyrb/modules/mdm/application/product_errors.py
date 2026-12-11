"""P2.2 product catalogue error taxonomy. Pure AppError subclasses.
A foreign resource is indistinguishable from a missing one (Batch K pattern)."""

from __future__ import annotations

from pyrb.platform.errors import AppError


class ProductNotFoundError(AppError):
    status_code = 404
    code = "mdm.product_not_found"
    title = "Product Not Found"
    safe_detail = "The product does not exist in this organization."


class ProductInvalidError(AppError):
    status_code = 422
    code = "mdm.product_invalid"
    title = "Invalid Product"
    safe_detail = "The product fields do not satisfy the validation rules."


class ProductConflictError(AppError):
    status_code = 409
    code = "mdm.product_conflict"
    title = "Product Conflict"
    safe_detail = "A product with that code or external reference already exists here."


class ProductInactiveError(AppError):
    status_code = 409
    code = "mdm.product_inactive"
    title = "Product Inactive"
    safe_detail = "The product is inactive; reactivate it before modifying its records."


class CategoryNotFoundError(AppError):
    status_code = 404
    code = "mdm.category_not_found"
    title = "Category Not Found"
    safe_detail = "The category does not exist in this organization."


class CategoryInvalidError(AppError):
    status_code = 422
    code = "mdm.category_invalid"
    title = "Invalid Category"
    safe_detail = "The category fields do not satisfy the validation rules."


class CategoryConflictError(AppError):
    status_code = 409
    code = "mdm.category_conflict"
    title = "Category Conflict"
    safe_detail = "A category with that code already exists in this organization."


class CategoryInactiveError(AppError):
    status_code = 409
    code = "mdm.category_inactive"
    title = "Category Inactive"
    safe_detail = "The category is inactive and cannot be assigned or extended."


class CategoryCycleError(AppError):
    status_code = 409
    code = "mdm.category_cycle"
    title = "Category Hierarchy Cycle"
    safe_detail = "The category cannot be its own ancestor or descendant."


class CategoryDepthError(AppError):
    status_code = 422
    code = "mdm.category_depth_exceeded"
    title = "Category Hierarchy Too Deep"
    safe_detail = "The category hierarchy exceeds the maximum supported depth."


class CategoryHasActiveChildrenError(AppError):
    status_code = 409
    code = "mdm.category_has_active_children"
    title = "Category Has Active Children"
    safe_detail = "Deactivate all child categories before deactivating this category."


class VariantNotFoundError(AppError):
    status_code = 404
    code = "mdm.variant_not_found"
    title = "Variant Not Found"
    safe_detail = "The variant does not exist for this product."


class VariantInvalidError(AppError):
    status_code = 422
    code = "mdm.variant_invalid"
    title = "Invalid Variant"
    safe_detail = "The variant fields do not satisfy the validation rules."


class VariantConflictError(AppError):
    status_code = 409
    code = "mdm.variant_conflict"
    title = "Variant Conflict"
    safe_detail = "That variant code or attribute combination already exists for this product."


class VariantInactiveError(AppError):
    status_code = 409
    code = "mdm.variant_inactive"
    title = "Variant Inactive"
    safe_detail = "The variant is inactive; reactivate it before modifying its values."


class AttributeNotFoundError(AppError):
    status_code = 404
    code = "mdm.attribute_not_found"
    title = "Attribute Not Found"
    safe_detail = "The attribute definition does not exist in this organization."


class AttributeInvalidError(AppError):
    status_code = 422
    code = "mdm.attribute_invalid"
    title = "Invalid Attribute Definition"
    safe_detail = "The attribute definition does not satisfy the validation rules."


class AttributeConflictError(AppError):
    status_code = 409
    code = "mdm.attribute_conflict"
    title = "Attribute Conflict"
    safe_detail = "An attribute definition with that code already exists here."


class AttributeInactiveError(AppError):
    status_code = 409
    code = "mdm.attribute_inactive"
    title = "Attribute Inactive"
    safe_detail = "The attribute definition is inactive and cannot be assigned."


class AttributeValueInvalidError(AppError):
    status_code = 422
    code = "mdm.attribute_value_invalid"
    title = "Invalid Attribute Value"
    safe_detail = "The value does not satisfy the attribute definition."
