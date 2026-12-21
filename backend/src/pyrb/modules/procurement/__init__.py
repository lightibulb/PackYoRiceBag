"""Procurement public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562), matching iam/org/mdm/config/fiscal: an eager facade
would execute application imports whenever a submodule is imported.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.procurement.application import permissions
    from pyrb.modules.procurement.application.dto import (
        ContractDetailView,
        ContractLineView,
        ContractView,
        PurchaseOrderDetailView,
        PurchaseOrderLineView,
        PurchaseOrderView,
    )
    from pyrb.modules.procurement.application.queries import (
        contract_detail_view,
        contract_view,
        get_contract,
        get_contract_detail,
        get_purchase_order,
        get_purchase_order_detail,
        list_contracts,
        list_purchase_orders,
        purchase_order_detail_view,
        purchase_order_view,
    )
    from pyrb.modules.procurement.domain.errors import (
        ContractExpiredError,
        ContractInUseError,
        ContractNotFoundError,
        DuplicateReferenceError,
        InsufficientAllocationError,
        InvalidTransitionError,
        PriceInvalidError,
        ProcurementInvalidError,
        ProductNotEligibleError,
        PurchaseOrderNotFoundError,
        QuantityInvalidError,
        SupplierNotEligibleError,
        UnitIncompatibleError,
        VersionConflictError,
    )
    from pyrb.modules.procurement.domain.rules import (
        CONSUMING_PO_STATUSES,
        CONTRACT_STATUS_APPROVED,
        CONTRACT_STATUSES,
        PO_STATUSES,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "CONTRACT_STATUSES": ("pyrb.modules.procurement.domain.rules", "CONTRACT_STATUSES"),
    "CONTRACT_STATUS_APPROVED": (
        "pyrb.modules.procurement.domain.rules",
        "CONTRACT_STATUS_APPROVED",
    ),
    "CONSUMING_PO_STATUSES": (
        "pyrb.modules.procurement.domain.rules",
        "CONSUMING_PO_STATUSES",
    ),
    "PO_STATUSES": ("pyrb.modules.procurement.domain.rules", "PO_STATUSES"),
    "ContractDetailView": (
        "pyrb.modules.procurement.application.dto",
        "ContractDetailView",
    ),
    "ContractExpiredError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractExpiredError",
    ),
    "ContractInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractInUseError",
    ),
    "ContractLineView": ("pyrb.modules.procurement.application.dto", "ContractLineView"),
    "ContractNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractNotFoundError",
    ),
    "ContractView": ("pyrb.modules.procurement.application.dto", "ContractView"),
    "DuplicateReferenceError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateReferenceError",
    ),
    "InsufficientAllocationError": (
        "pyrb.modules.procurement.domain.errors",
        "InsufficientAllocationError",
    ),
    "InvalidTransitionError": (
        "pyrb.modules.procurement.domain.errors",
        "InvalidTransitionError",
    ),
    "PriceInvalidError": ("pyrb.modules.procurement.domain.errors", "PriceInvalidError"),
    "ProcurementInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ProcurementInvalidError",
    ),
    "ProductNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ProductNotEligibleError",
    ),
    "PurchaseOrderDetailView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderDetailView",
    ),
    "PurchaseOrderLineView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderLineView",
    ),
    "PurchaseOrderNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "PurchaseOrderNotFoundError",
    ),
    "PurchaseOrderView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderView",
    ),
    "QuantityInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "QuantityInvalidError",
    ),
    "SupplierNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "SupplierNotEligibleError",
    ),
    "UnitIncompatibleError": (
        "pyrb.modules.procurement.domain.errors",
        "UnitIncompatibleError",
    ),
    "VersionConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "VersionConflictError",
    ),
    "contract_detail_view": (
        "pyrb.modules.procurement.application.queries",
        "contract_detail_view",
    ),
    "contract_view": ("pyrb.modules.procurement.application.queries", "contract_view"),
    "get_contract": ("pyrb.modules.procurement.application.queries", "get_contract"),
    "get_contract_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_contract_detail",
    ),
    "get_purchase_order": (
        "pyrb.modules.procurement.application.queries",
        "get_purchase_order",
    ),
    "get_purchase_order_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_purchase_order_detail",
    ),
    "list_contracts": ("pyrb.modules.procurement.application.queries", "list_contracts"),
    "list_purchase_orders": (
        "pyrb.modules.procurement.application.queries",
        "list_purchase_orders",
    ),
    "permissions": ("pyrb.modules.procurement.application", "permissions"),
    "purchase_order_detail_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_detail_view",
    ),
    "purchase_order_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_view",
    ),
}

__all__ = [
    "CONSUMING_PO_STATUSES",
    "CONTRACT_STATUSES",
    "CONTRACT_STATUS_APPROVED",
    "PO_STATUSES",
    "ContractDetailView",
    "ContractExpiredError",
    "ContractInUseError",
    "ContractLineView",
    "ContractNotFoundError",
    "ContractView",
    "DuplicateReferenceError",
    "InsufficientAllocationError",
    "InvalidTransitionError",
    "PriceInvalidError",
    "ProcurementInvalidError",
    "ProductNotEligibleError",
    "PurchaseOrderDetailView",
    "PurchaseOrderLineView",
    "PurchaseOrderNotFoundError",
    "PurchaseOrderView",
    "QuantityInvalidError",
    "SupplierNotEligibleError",
    "UnitIncompatibleError",
    "VersionConflictError",
    "contract_detail_view",
    "contract_view",
    "get_contract",
    "get_contract_detail",
    "get_purchase_order",
    "get_purchase_order_detail",
    "list_contracts",
    "list_purchase_orders",
    "permissions",
    "purchase_order_detail_view",
    "purchase_order_view",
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
