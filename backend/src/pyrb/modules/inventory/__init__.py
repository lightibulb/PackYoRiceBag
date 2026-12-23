"""inventory public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562). Inventory owns physical stock facts: lots, stock
transactions, the append-only stock movement ledger, and transactional balances.
Procurement receipt handlers call the receiving/reversal services inside their
own transaction; inventory never commits.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.inventory.application.dto import (
        InboundStockResult,
        InventoryLotView,
        ReversalStockResult,
        StockBalanceView,
        StockMovementView,
        StockTransactionView,
    )
    from pyrb.modules.inventory.application.queries import (
        get_balance_for_lot,
        get_lot,
        get_lot_by_origin,
        get_lots_by_ids,
        get_transaction,
        list_movements_for_source,
        list_movements_for_transaction,
    )
    from pyrb.modules.inventory.application.receiving import (
        receive_purchase_lot,
        reverse_purchase_lot,
    )
    from pyrb.modules.inventory.domain.errors import (
        InventoryInvalidError,
        InventoryLotConflictError,
        InventoryLotNotFoundError,
        InventoryQuantityUnavailableError,
        InventoryTransactionNotFoundError,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "InboundStockResult": (
        "pyrb.modules.inventory.application.dto",
        "InboundStockResult",
    ),
    "InventoryInvalidError": (
        "pyrb.modules.inventory.domain.errors",
        "InventoryInvalidError",
    ),
    "InventoryLotConflictError": (
        "pyrb.modules.inventory.domain.errors",
        "InventoryLotConflictError",
    ),
    "InventoryLotNotFoundError": (
        "pyrb.modules.inventory.domain.errors",
        "InventoryLotNotFoundError",
    ),
    "InventoryLotView": ("pyrb.modules.inventory.application.dto", "InventoryLotView"),
    "InventoryQuantityUnavailableError": (
        "pyrb.modules.inventory.domain.errors",
        "InventoryQuantityUnavailableError",
    ),
    "InventoryTransactionNotFoundError": (
        "pyrb.modules.inventory.domain.errors",
        "InventoryTransactionNotFoundError",
    ),
    "ReversalStockResult": (
        "pyrb.modules.inventory.application.dto",
        "ReversalStockResult",
    ),
    "StockBalanceView": ("pyrb.modules.inventory.application.dto", "StockBalanceView"),
    "StockMovementView": ("pyrb.modules.inventory.application.dto", "StockMovementView"),
    "StockTransactionView": (
        "pyrb.modules.inventory.application.dto",
        "StockTransactionView",
    ),
    "get_balance_for_lot": (
        "pyrb.modules.inventory.application.queries",
        "get_balance_for_lot",
    ),
    "get_lot": ("pyrb.modules.inventory.application.queries", "get_lot"),
    "get_lot_by_origin": (
        "pyrb.modules.inventory.application.queries",
        "get_lot_by_origin",
    ),
    "get_lots_by_ids": (
        "pyrb.modules.inventory.application.queries",
        "get_lots_by_ids",
    ),
    "get_transaction": ("pyrb.modules.inventory.application.queries", "get_transaction"),
    "list_movements_for_source": (
        "pyrb.modules.inventory.application.queries",
        "list_movements_for_source",
    ),
    "list_movements_for_transaction": (
        "pyrb.modules.inventory.application.queries",
        "list_movements_for_transaction",
    ),
    "receive_purchase_lot": (
        "pyrb.modules.inventory.application.receiving",
        "receive_purchase_lot",
    ),
    "reverse_purchase_lot": (
        "pyrb.modules.inventory.application.receiving",
        "reverse_purchase_lot",
    ),
}

__all__ = [
    "InboundStockResult",
    "InventoryInvalidError",
    "InventoryLotConflictError",
    "InventoryLotNotFoundError",
    "InventoryLotView",
    "InventoryQuantityUnavailableError",
    "InventoryTransactionNotFoundError",
    "ReversalStockResult",
    "StockBalanceView",
    "StockMovementView",
    "StockTransactionView",
    "get_balance_for_lot",
    "get_lot",
    "get_lot_by_origin",
    "get_lots_by_ids",
    "get_transaction",
    "list_movements_for_source",
    "list_movements_for_transaction",
    "receive_purchase_lot",
    "reverse_purchase_lot",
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
