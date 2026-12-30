"""mdm public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562), matching iam/org/fiscal/config: an eager facade
would execute heavy application imports whenever ANY submodule is imported.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.mdm.application.commands.imports import ABANDONMENT_WINDOW_DAYS
    from pyrb.modules.mdm.application.dto import (
        DuplicateWarning,
        PartyAddressView,
        PartyContactView,
        PartyRoleView,
        PartyView,
    )
    from pyrb.modules.mdm.application.errors import (
        PartyInactiveError,
        PartyNotFoundError,
    )
    from pyrb.modules.mdm.application.product_dto import (
        ProductAttributeView,
        ProductCategoryView,
        ProductVariantView,
        ProductView,
    )
    from pyrb.modules.mdm.application.product_errors import (
        ProductInactiveError,
        ProductNotFoundError,
    )
    from pyrb.modules.mdm.application.product_queries import (
        get_product,
        get_variant,
        list_products,
    )
    from pyrb.modules.mdm.application.product_rules import PRODUCT_TYPES
    from pyrb.modules.mdm.application.queries import get_party, has_active_role
    from pyrb.modules.mdm.application.rules import ROLE_CODES
    from pyrb.modules.mdm.application.uom_catalogue import DIMENSION_CODES
    from pyrb.modules.mdm.application.uom_dto import (
        ConversionView,
        ProductUnitView,
        UnitView,
    )
    from pyrb.modules.mdm.application.uom_errors import (
        ConversionIncompatibleError,
        UnitNotFoundError,
    )
    from pyrb.modules.mdm.application.uom_queries import (
        convert_quantity,
        get_product_base_unit,
        get_unit,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "ABANDONMENT_WINDOW_DAYS": (
        "pyrb.modules.mdm.application.commands.imports",
        "ABANDONMENT_WINDOW_DAYS",
    ),
    "DuplicateWarning": ("pyrb.modules.mdm.application.dto", "DuplicateWarning"),
    "PartyAddressView": ("pyrb.modules.mdm.application.dto", "PartyAddressView"),
    "PartyContactView": ("pyrb.modules.mdm.application.dto", "PartyContactView"),
    "PartyInactiveError": ("pyrb.modules.mdm.application.errors", "PartyInactiveError"),
    "PartyNotFoundError": ("pyrb.modules.mdm.application.errors", "PartyNotFoundError"),
    "PartyRoleView": ("pyrb.modules.mdm.application.dto", "PartyRoleView"),
    "PartyView": ("pyrb.modules.mdm.application.dto", "PartyView"),
    "ROLE_CODES": ("pyrb.modules.mdm.application.rules", "ROLE_CODES"),
    "get_party": ("pyrb.modules.mdm.application.queries", "get_party"),
    "has_active_role": ("pyrb.modules.mdm.application.queries", "has_active_role"),
    "PRODUCT_TYPES": ("pyrb.modules.mdm.application.product_rules", "PRODUCT_TYPES"),
    "ProductAttributeView": ("pyrb.modules.mdm.application.product_dto", "ProductAttributeView"),
    "ProductCategoryView": ("pyrb.modules.mdm.application.product_dto", "ProductCategoryView"),
    "ProductVariantView": ("pyrb.modules.mdm.application.product_dto", "ProductVariantView"),
    "ProductView": ("pyrb.modules.mdm.application.product_dto", "ProductView"),
    "ProductInactiveError": ("pyrb.modules.mdm.application.product_errors", "ProductInactiveError"),
    "ProductNotFoundError": ("pyrb.modules.mdm.application.product_errors", "ProductNotFoundError"),
    "get_product": ("pyrb.modules.mdm.application.product_queries", "get_product"),
    "get_variant": ("pyrb.modules.mdm.application.product_queries", "get_variant"),
    "list_products": ("pyrb.modules.mdm.application.product_queries", "list_products"),
    "DIMENSION_CODES": ("pyrb.modules.mdm.application.uom_catalogue", "DIMENSION_CODES"),
    "ConversionView": ("pyrb.modules.mdm.application.uom_dto", "ConversionView"),
    "ProductUnitView": ("pyrb.modules.mdm.application.uom_dto", "ProductUnitView"),
    "UnitView": ("pyrb.modules.mdm.application.uom_dto", "UnitView"),
    "ConversionIncompatibleError": (
        "pyrb.modules.mdm.application.uom_errors",
        "ConversionIncompatibleError",
    ),
    "UnitNotFoundError": ("pyrb.modules.mdm.application.uom_errors", "UnitNotFoundError"),
    "convert_quantity": ("pyrb.modules.mdm.application.uom_queries", "convert_quantity"),
    "get_product_base_unit": ("pyrb.modules.mdm.application.uom_queries", "get_product_base_unit"),
    "get_unit": ("pyrb.modules.mdm.application.uom_queries", "get_unit"),
}

__all__ = [
    "ABANDONMENT_WINDOW_DAYS",
    "DIMENSION_CODES",
    "PRODUCT_TYPES",
    "ROLE_CODES",
    "ConversionIncompatibleError",
    "ConversionView",
    "DuplicateWarning",
    "PartyAddressView",
    "PartyContactView",
    "PartyInactiveError",
    "PartyNotFoundError",
    "PartyRoleView",
    "PartyView",
    "ProductAttributeView",
    "ProductCategoryView",
    "ProductInactiveError",
    "ProductNotFoundError",
    "ProductUnitView",
    "ProductVariantView",
    "ProductView",
    "UnitNotFoundError",
    "UnitView",
    "convert_quantity",
    "get_party",
    "get_product",
    "get_product_base_unit",
    "get_unit",
    "get_variant",
    "has_active_role",
    "list_products",
]


def __getattr__(name: str) -> Any:
    try:
        dotted, attr = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(import_module(dotted), attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
