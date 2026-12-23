"""Pure P3.4 purchase-receipt rules. No ORM, no HTTP, no infrastructure.

Physical quantity = P3.2 canonical KG net load. Quality-adjusted commercial
quantity comes from the pinned P3.3 evaluation and never changes the physical
inventory quantity. Quantities are Decimal context 28 with final display
quantization half-even at scale 12; comparisons are exact (no rounding up).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final

from pyrb.modules.procurement.domain.errors import (
    InvalidTransitionError,
    PurchaseReceiptInvalidError,
    ReceiptOverQuantityError,
)

RECEIPT_STATUS_DRAFT: Final = "draft"
RECEIPT_STATUS_POSTED: Final = "posted"
RECEIPT_STATUS_CANCELLED: Final = "cancelled"
RECEIPT_STATUS_REVERSED: Final = "reversed"
RECEIPT_STATUSES: Final = frozenset(
    {
        RECEIPT_STATUS_DRAFT,
        RECEIPT_STATUS_POSTED,
        RECEIPT_STATUS_CANCELLED,
        RECEIPT_STATUS_REVERSED,
    }
)
RECEIPT_ACTIVE_STATUSES: Final = frozenset({RECEIPT_STATUS_DRAFT, RECEIPT_STATUS_POSTED})
RECEIPT_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    RECEIPT_STATUS_DRAFT: frozenset({RECEIPT_STATUS_POSTED, RECEIPT_STATUS_CANCELLED}),
    RECEIPT_STATUS_POSTED: frozenset({RECEIPT_STATUS_REVERSED}),
    RECEIPT_STATUS_CANCELLED: frozenset(),
    RECEIPT_STATUS_REVERSED: frozenset(),
}

CALC_PRECISION: Final = 28
KG_SCALE: Final = 12
_KG_QUANTUM: Final = Decimal("0.000000000001")
_MAX_KG: Final = Decimal("1000000000000")


def assert_receipt_transition(current: str, target: str) -> None:
    if target not in RECEIPT_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(
            f"Purchase receipt transition from {current!r} to {target!r} is not permitted."
        )


def validate_receipt_date(value: date | None) -> date:
    today = datetime.now(UTC).date()
    if value is None:
        return today
    if value > today:
        raise PurchaseReceiptInvalidError("receipt_date must not be in the future.")
    return value


def quantize_kg(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        try:
            return Decimal(value).quantize(_KG_QUANTUM, rounding=ROUND_HALF_EVEN)
        except InvalidOperation as exc:
            raise PurchaseReceiptInvalidError(
                "Quantity cannot be represented at the supported KG scale."
            ) from exc


def _parse_positive_line_quantity(raw: Any, *, field: str) -> Decimal:
    if isinstance(raw, (bool, float)):
        raise PurchaseReceiptInvalidError(f"{field} must be a decimal string or integer.")
    try:
        value = Decimal(raw) if not isinstance(raw, str) else Decimal(raw.strip())
    except InvalidOperation as exc:
        raise PurchaseReceiptInvalidError(f"{field} is not a valid decimal.") from exc
    if not value.is_finite() or value <= 0:
        raise PurchaseReceiptInvalidError(f"{field} must be finite and strictly positive.")
    return value


def _parse_factor(raw: Any, *, field: str) -> Decimal:
    value = _parse_positive_line_quantity(raw, field=field)
    if value >= _MAX_KG:
        raise PurchaseReceiptInvalidError(f"{field} exceeds the supported envelope.")
    return value


def allowed_commitment_kg(
    quantity: Any,
    unit_factor: Any,
    *,
    tolerance_percent: Any | None = None,
) -> Decimal:
    """Exact KG allowed for a commitment line using snapshotted factors.

    Contract-line tolerance is an approved P3.1 field; no tolerance is invented.
    """
    qty = _parse_positive_line_quantity(quantity, field="commitment_quantity")
    factor = _parse_factor(unit_factor, field="unit_factor")
    tolerance = Decimal("0")
    if tolerance_percent is not None:
        if isinstance(tolerance_percent, (bool, float)):
            raise PurchaseReceiptInvalidError(
                "quantity_tolerance_percent must be a decimal string or integer."
            )
        try:
            tolerance = Decimal(str(tolerance_percent).strip())
        except InvalidOperation as exc:
            raise PurchaseReceiptInvalidError(
                "quantity_tolerance_percent is not a valid decimal."
            ) from exc
        if not tolerance.is_finite() or tolerance < 0 or tolerance > 100:
            raise PurchaseReceiptInvalidError(
                "quantity_tolerance_percent must be between 0 and 100."
            )
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        allowed = qty * factor * (Decimal("1") + tolerance / Decimal("100"))
    if allowed >= _MAX_KG:
        raise PurchaseReceiptInvalidError("Allowed quantity exceeds the supported envelope.")
    return allowed


def remaining_receivable_kg(allowed_kg: Decimal, received_kg: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        return allowed_kg - received_kg


def assert_receipt_within_remaining(
    receipt_quantity_kg: Decimal,
    allowed_kg: Decimal,
    received_kg: Decimal,
) -> None:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        remaining = allowed_kg - received_kg
        if receipt_quantity_kg > remaining:
            raise ReceiptOverQuantityError()
