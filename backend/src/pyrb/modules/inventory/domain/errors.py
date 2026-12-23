"""Inventory domain error taxonomy. Pure subclasses of AppError."""

from __future__ import annotations

from pyrb.platform.errors import AppError


class InventoryInvalidError(AppError):
    status_code = 422
    code = "inventory.invalid"
    title = "Invalid Inventory Operation"
    safe_detail = "The inventory operation does not satisfy validation rules."


class InventoryLotNotFoundError(AppError):
    status_code = 404
    code = "inventory.lot_not_found"
    title = "Inventory Lot Not Found"
    safe_detail = "The inventory lot does not exist in this organization."


class InventoryTransactionNotFoundError(AppError):
    status_code = 404
    code = "inventory.transaction_not_found"
    title = "Stock Transaction Not Found"
    safe_detail = "The stock transaction does not exist in this organization."


class InventoryLotConflictError(AppError):
    status_code = 409
    code = "inventory.lot_conflict"
    title = "Inventory Lot Conflict"
    safe_detail = "The inventory lot or source movement already exists."


class InventoryQuantityUnavailableError(AppError):
    status_code = 409
    code = "inventory.quantity_unavailable"
    title = "Inventory Quantity Unavailable"
    safe_detail = (
        "The requested stock reversal exceeds available unreserved inventory "
        "for this lot and location."
    )
