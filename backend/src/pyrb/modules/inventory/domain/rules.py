"""Pure inventory rules for the P3.4 receiving subset.

No SQLAlchemy, no FastAPI, no infrastructure imports. Quantities are canonical
KG decimals (scale <= 12, finite, strictly positive below 10^12). Movement rows
are append-only; balances are derived aggregates updated in the same
transaction and may never go negative or below reserved quantity.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final

from pyrb.modules.inventory.domain.errors import (
    InventoryInvalidError,
    InventoryQuantityUnavailableError,
)

MOVEMENT_KIND_RECEIPT: Final = "receipt"
MOVEMENT_KIND_REVERSAL: Final = "reversal"
MOVEMENT_KINDS: Final = frozenset({MOVEMENT_KIND_RECEIPT, MOVEMENT_KIND_REVERSAL})

TRANSACTION_TYPE_RECEIPT: Final = "purchase_receipt"
TRANSACTION_TYPE_REVERSAL: Final = "purchase_receipt_reversal"
TRANSACTION_TYPES: Final = frozenset({TRANSACTION_TYPE_RECEIPT, TRANSACTION_TYPE_REVERSAL})

CUSTODY_OWNED: Final = "owned"
CUSTODY_CLASSES: Final = frozenset(
    {"owned", "toll_in", "amanat_in", "consignment_in", "customer_owned"}
)
STAGE_PADDY: Final = "paddy"
CONDITION_UNRESTRICTED: Final = "unrestricted"
CONDITION_CODES: Final = frozenset({"unrestricted", "quarantine", "damaged", "blocked"})
CANONICAL_UNIT_CODE: Final = "KG"

CALC_PRECISION: Final = 28
QUANTITY_SCALE: Final = 12
MAX_QUANTITY: Final = Decimal("1000000000000")
_QUANTUM: Final = Decimal("0.000000000001")


def validate_positive_quantity(raw: Any, *, field: str = "quantity") -> Decimal:
    if isinstance(raw, bool):
        raise InventoryInvalidError(f"{field} must not be a boolean.")
    if isinstance(raw, float):
        raise InventoryInvalidError(f"{field} must be a decimal string or integer.")
    try:
        if isinstance(raw, int):
            value = Decimal(raw)
        elif isinstance(raw, Decimal):
            value = raw
        elif isinstance(raw, str):
            value = Decimal(raw.strip())
        else:
            raise InventoryInvalidError(f"{field} must be a decimal string or integer.")
    except InvalidOperation as exc:
        raise InventoryInvalidError(f"{field} is not a valid decimal.") from exc
    if not value.is_finite():
        raise InventoryInvalidError(f"{field} must be finite.")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -QUANTITY_SCALE:
        raise InventoryInvalidError(f"{field} exceeds {QUANTITY_SCALE} decimal places.")
    if value <= 0:
        raise InventoryInvalidError(f"{field} must be strictly positive.")
    if abs(value) >= MAX_QUANTITY:
        raise InventoryInvalidError(f"{field} exceeds the supported numeric envelope.")
    return value


def quantize_quantity(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        try:
            return value.quantize(_QUANTUM, rounding=ROUND_HALF_EVEN)
        except InvalidOperation as exc:
            raise InventoryInvalidError(
                "Quantity cannot be represented at the supported scale."
            ) from exc


def signed_movement_quantity(kind: str, quantity: Decimal) -> Decimal:
    if kind not in MOVEMENT_KINDS:
        raise InventoryInvalidError("Unknown inventory movement kind.")
    validated = validate_positive_quantity(quantity)
    if kind == MOVEMENT_KIND_RECEIPT:
        return validated
    return -validated


def assert_balance_available(
    on_hand_qty: Decimal,
    reserved_qty: Decimal,
    requested_quantity: Decimal,
) -> None:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        available = Decimal(on_hand_qty) - Decimal(reserved_qty)
        if requested_quantity > available:
            raise InventoryQuantityUnavailableError()
