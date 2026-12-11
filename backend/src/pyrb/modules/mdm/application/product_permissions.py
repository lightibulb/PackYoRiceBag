"""P2.2 product permission codes. Seeded by migration 0026 (frozen literals).
Organization-scoped only. Product categories and business roles are NOT
authorization roles (ADR-019/020)."""

from __future__ import annotations

from typing import Final

PRODUCTS_READ: Final = "mdm:products.read"
PRODUCTS_CREATE: Final = "mdm:products.create"
PRODUCTS_UPDATE: Final = "mdm:products.update"
PRODUCTS_DEACTIVATE: Final = "mdm:products.deactivate"
PRODUCT_CATEGORIES_MANAGE: Final = "mdm:product_categories.manage"
PRODUCT_VARIANTS_MANAGE: Final = "mdm:product_variants.manage"
PRODUCT_ATTRIBUTES_MANAGE: Final = "mdm:product_attributes.manage"

# Descriptions MUST match migration 0026 (contract test pins both).
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (PRODUCTS_READ, "List and view products, categories, attributes and variants."),
    (PRODUCTS_CREATE, "Create a product record."),
    (PRODUCTS_UPDATE, "Update product fields and reactivate a product."),
    (PRODUCTS_DEACTIVATE, "Deactivate a product."),
    (PRODUCT_CATEGORIES_MANAGE, "Create and manage product categories and their hierarchy."),
    (PRODUCT_VARIANTS_MANAGE, "Create and manage product variants."),
    (PRODUCT_ATTRIBUTES_MANAGE, "Create and manage product attribute definitions."),
)
