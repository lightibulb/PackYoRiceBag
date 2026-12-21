"""Pure procurement rules (P3.1). No SQLAlchemy, no FastAPI, no infrastructure.

Precision model (P0.3 D4 / D14):
- quantities: NUMERIC(18,3), positive, scale <= 3
- unit prices: NUMERIC(18,6), positive, scale <= 6
- money: NUMERIC(18,2), final ROUND_HALF_EVEN quantize at line computation;
  intermediate calculations use Decimal context 28 and are never quantized early
- unit factors: NUMERIC(24,12) snapshotted on every line so later master-data
  changes cannot silently rewrite historical commitments
"""

from __future__ import annotations

import re
from decimal import (
    ROUND_HALF_EVEN,
    Decimal,
    InvalidOperation,
    localcontext,
)
from typing import Any, Final

from pyrb.modules.procurement.domain.errors import (
    AmendmentInvalidError,
    InsufficientAllocationError,
    InvalidTransitionError,
    PriceInvalidError,
    ProcurementInvalidError,
    QuantityInvalidError,
)

CONTRACT_STATUS_DRAFT: Final = "draft"
CONTRACT_STATUS_PENDING_APPROVAL: Final = "pending_approval"
CONTRACT_STATUS_APPROVED: Final = "approved"
CONTRACT_STATUS_CLOSED: Final = "closed"
CONTRACT_STATUS_CANCELLED: Final = "cancelled"
CONTRACT_STATUSES: Final = frozenset(
    {
        CONTRACT_STATUS_DRAFT,
        CONTRACT_STATUS_PENDING_APPROVAL,
        CONTRACT_STATUS_APPROVED,
        CONTRACT_STATUS_CLOSED,
        CONTRACT_STATUS_CANCELLED,
    }
)
CONTRACT_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    CONTRACT_STATUS_DRAFT: frozenset({CONTRACT_STATUS_PENDING_APPROVAL, CONTRACT_STATUS_CANCELLED}),
    CONTRACT_STATUS_PENDING_APPROVAL: frozenset(
        {CONTRACT_STATUS_APPROVED, CONTRACT_STATUS_CANCELLED}
    ),
    CONTRACT_STATUS_APPROVED: frozenset({CONTRACT_STATUS_CLOSED, CONTRACT_STATUS_CANCELLED}),
    CONTRACT_STATUS_CLOSED: frozenset(),
    CONTRACT_STATUS_CANCELLED: frozenset(),
}

PO_STATUS_DRAFT: Final = "draft"
PO_STATUS_PENDING_APPROVAL: Final = "pending_approval"
PO_STATUS_APPROVED: Final = "approved"
PO_STATUS_ISSUED: Final = "issued"
PO_STATUS_CANCELLED: Final = "cancelled"
PO_STATUSES: Final = frozenset(
    {
        PO_STATUS_DRAFT,
        PO_STATUS_PENDING_APPROVAL,
        PO_STATUS_APPROVED,
        PO_STATUS_ISSUED,
        PO_STATUS_CANCELLED,
    }
)
PO_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    PO_STATUS_DRAFT: frozenset({PO_STATUS_PENDING_APPROVAL, PO_STATUS_CANCELLED}),
    PO_STATUS_PENDING_APPROVAL: frozenset({PO_STATUS_APPROVED, PO_STATUS_CANCELLED}),
    PO_STATUS_APPROVED: frozenset({PO_STATUS_ISSUED, PO_STATUS_CANCELLED}),
    PO_STATUS_ISSUED: frozenset({PO_STATUS_CANCELLED}),
    PO_STATUS_CANCELLED: frozenset(),
}
CONSUMING_PO_STATUSES: Final = frozenset({PO_STATUS_APPROVED, PO_STATUS_ISSUED})

CALC_PRECISION: Final = 28
QUANTITY_SCALE: Final = 3
PRICE_SCALE: Final = 6
FACTOR_SCALE: Final = 12
MONEY_SCALE: Final = 2
ROUNDING_MODE: Final = "half_even"
_MAX_QUANTITY: Final = Decimal("1000000000000")
_MAX_PRICE: Final = Decimal("1000000000000")
_MAX_MONEY: Final = Decimal("10000000000000000")
_QUANTITY_QUANTUM = Decimal("0.001")
_PRICE_QUANTUM = Decimal("0.000001")
_MONEY_QUANTUM = Decimal("0.01")
_FACTOR_QUANTUM = Decimal("0.000000000001")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def normalize_required_text(
    value: Any,
    *,
    field: str,
    max_length: int,
    error: type = ProcurementInvalidError,
) -> str:
    if not isinstance(value, str):
        raise error(f"{field} must be a string.")
    cleaned = " ".join(value.split())
    if not cleaned:
        raise error(f"{field} must not be empty.")
    if len(cleaned) > max_length:
        raise error(f"{field} exceeds {max_length} characters.")
    return cleaned


def normalize_optional_text(
    value: Any,
    *,
    field: str,
    max_length: int,
    error: type = ProcurementInvalidError,
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise error(f"{field} must be a string or null.")
    cleaned = " ".join(value.split())
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise error(f"{field} exceeds {max_length} characters.")
    return cleaned


def normalize_currency(value: Any) -> str:
    if not isinstance(value, str):
        raise ProcurementInvalidError("currency must be a three-letter ISO code.")
    cleaned = value.strip().upper()
    if not _CURRENCY_RE.match(cleaned):
        raise ProcurementInvalidError("currency must be a three-letter ISO code.")
    return cleaned


def _parse_decimal(
    raw: Any,
    *,
    field: str,
    max_scale: int,
    max_magnitude: Decimal,
    error: type = ProcurementInvalidError,
) -> Decimal:
    """Reject bools (bool is int subclass) and binary floats outright."""
    if isinstance(raw, bool):
        raise error(f"{field} must be a decimal string or integer, not a boolean.")
    if isinstance(raw, float):
        raise error(f"{field} must be a decimal string or integer, not a binary float.")
    try:
        if isinstance(raw, int):
            value = Decimal(raw)
        elif isinstance(raw, Decimal):
            value = raw
        elif isinstance(raw, str):
            value = Decimal(raw.strip())
        else:
            raise error(f"{field} must be a decimal string or integer.")
    except InvalidOperation as exc:
        raise error(f"{field} is not a valid decimal.") from exc
    if not value.is_finite():
        raise error(f"{field} must be finite.")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -max_scale:
        raise error(f"{field} exceeds {max_scale} decimal places.")
    if abs(value) >= max_magnitude:
        raise error(f"{field} exceeds the supported numeric envelope.")
    return value


def validate_quantity(raw: Any, *, field: str = "quantity") -> Decimal:
    value = _parse_decimal(
        raw,
        field=field,
        max_scale=QUANTITY_SCALE,
        max_magnitude=_MAX_QUANTITY,
        error=QuantityInvalidError,
    )
    if value <= 0:
        raise QuantityInvalidError(f"{field} must be strictly positive.")
    return value


def validate_optional_tolerance(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    value = _parse_decimal(
        raw,
        field="quantity_tolerance_percent",
        max_scale=6,
        max_magnitude=Decimal("101"),
        error=ProcurementInvalidError,
    )
    if value < 0 or value > 100:
        raise ProcurementInvalidError("quantity_tolerance_percent must be between 0 and 100.")
    return value


def validate_unit_price(raw: Any, *, field: str = "unit_price") -> Decimal:
    value = _parse_decimal(
        raw,
        field=field,
        max_scale=PRICE_SCALE,
        max_magnitude=_MAX_PRICE,
        error=PriceInvalidError,
    )
    if value <= 0:
        raise PriceInvalidError(f"{field} must be strictly positive.")
    return value


def validate_positive_factor(raw: Any, *, field: str = "factor") -> Decimal:
    value = _parse_decimal(
        raw,
        field=field,
        max_scale=FACTOR_SCALE,
        max_magnitude=Decimal("1000000000000"),
        error=ProcurementInvalidError,
    )
    if value <= 0:
        raise ProcurementInvalidError(f"{field} must be strictly positive.")
    return value


def validate_date_order(
    start: Any,
    end: Any,
    *,
    start_field: str = "start_date",
    end_field: str = "end_date",
) -> None:
    if start is not None and end is not None and end < start:
        raise ProcurementInvalidError(f"{end_field} must not precede {start_field}.")


def assert_transition(current: str, target: str, transitions: dict[str, frozenset[str]]) -> None:
    if target == current:
        return
    if target not in transitions.get(current, frozenset()):
        raise InvalidTransitionError(f"Transition from {current!r} to {target!r} is not permitted.")


def assert_contract_amendable(status: str) -> None:
    if status != CONTRACT_STATUS_APPROVED:
        raise AmendmentInvalidError("Only an approved contract can be amended.")


def convert_snapshot_quantity(
    quantity: Decimal,
    source_factor: Decimal,
    target_factor: Decimal,
) -> Decimal:
    """Deterministic conversion using snapshotted factors (P2.3 math shape)."""
    if source_factor <= 0 or target_factor <= 0:
        raise ProcurementInvalidError("Unit conversion factors must be strictly positive.")
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        exact = quantity * source_factor / target_factor
        try:
            result = exact.quantize(_FACTOR_QUANTUM, rounding=ROUND_HALF_EVEN)
        except InvalidOperation as exc:
            raise QuantityInvalidError(
                "Converted quantity exceeds the supported envelope."
            ) from exc
    if quantity > 0 and result == 0:
        raise QuantityInvalidError("Converted quantity underflows the supported scale.")
    if abs(result) >= _MAX_QUANTITY:
        raise QuantityInvalidError("Converted quantity exceeds the supported envelope.")
    return result


def compute_line_amount(
    quantity: Decimal,
    unit_factor: Decimal,
    price_basis_quantity: Decimal,
    price_basis_unit_factor: Decimal,
    unit_price: Decimal,
) -> tuple[Decimal, dict[str, str]]:
    """Line amount = (quantity converted to price-basis unit) / basis qty * price.

    Intermediate arithmetic uses Decimal context 28 with NO intermediate
    quantization; final money is quantized once to 2dp ROUND_HALF_EVEN.
    """
    if unit_factor <= 0 or price_basis_unit_factor <= 0:
        raise ProcurementInvalidError("Unit conversion factors must be strictly positive.")
    if price_basis_quantity <= 0:
        raise QuantityInvalidError("price_basis_quantity must be strictly positive.")
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        in_basis = quantity * unit_factor / price_basis_unit_factor
        unrounded = in_basis / price_basis_quantity * unit_price
        try:
            amount = unrounded.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
        except InvalidOperation as exc:
            raise PriceInvalidError("Line amount exceeds the supported envelope.") from exc
    if amount <= 0:
        raise PriceInvalidError("Line amount must be strictly positive.")
    if abs(amount) >= _MAX_MONEY:
        raise PriceInvalidError("Line amount exceeds the supported envelope.")
    trace = {
        "quantity": format(quantity, "f"),
        "unit_factor": format(unit_factor, "f"),
        "price_basis_quantity": format(price_basis_quantity, "f"),
        "price_basis_unit_factor": format(price_basis_unit_factor, "f"),
        "unit_price": format(unit_price, "f"),
        "quantity_in_price_basis": format(in_basis, "f"),
        "unrounded_amount": format(unrounded, "f"),
        "line_amount": format(amount, "f"),
        "rounding_mode": ROUNDING_MODE,
        "scale": str(MONEY_SCALE),
    }
    return amount, trace


def sum_money(amounts: list[Decimal]) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        total = sum(amounts, Decimal("0"))
        total = total.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
    if total < 0:
        raise PriceInvalidError("Document total must not be negative.")
    if abs(total) >= _MAX_MONEY:
        raise PriceInvalidError("Document total exceeds the supported envelope.")
    return total


def allowed_contract_quantity(
    contracted_quantity: Decimal,
    tolerance_percent: Decimal | None,
) -> Decimal:
    tolerance = tolerance_percent or Decimal("0")
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        return contracted_quantity * (Decimal("1") + tolerance / Decimal("100"))


def assert_allocation_available(
    contracted_quantity: Decimal,
    tolerance_percent: Decimal | None,
    allocated_quantity: Decimal,
    requested_quantity: Decimal,
) -> None:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        allowed = allowed_contract_quantity(contracted_quantity, tolerance_percent)
        remaining = allowed - allocated_quantity
        if requested_quantity > remaining:
            raise InsufficientAllocationError()


def line_rounded_amount(line_amount: Any) -> Decimal:
    value = Decimal(str(line_amount))
    return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)


def quantity_for_db(value: Decimal) -> Decimal:
    return value.quantize(_QUANTITY_QUANTUM, rounding=ROUND_HALF_EVEN)


def price_for_db(value: Decimal) -> Decimal:
    return value.quantize(_PRICE_QUANTUM, rounding=ROUND_HALF_EVEN)
