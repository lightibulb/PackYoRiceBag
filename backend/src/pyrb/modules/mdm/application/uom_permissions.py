"""P2.3 permission codes. Seeded by migration 0027 (frozen literals there).
Measurement dimensions are NOT authorization roles."""

from __future__ import annotations

from typing import Final

UNITS_READ: Final = "mdm:units.read"
UNITS_MANAGE: Final = "mdm:units.manage"
PRODUCT_UNITS_MANAGE: Final = "mdm:product_units.manage"
PRODUCT_CONVERSIONS_MANAGE: Final = "mdm:product_conversions.manage"

# Descriptions MUST match migration 0027 (contract test pins both).
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (UNITS_READ, "List dimensions and units and perform unit conversions."),
    (UNITS_MANAGE, "Provision standard units and manage organization-defined units."),
    (PRODUCT_UNITS_MANAGE, "Manage product unit assignments and the product base unit."),
    (PRODUCT_CONVERSIONS_MANAGE, "Manage product-specific packaging conversions."),
)
