"""Pure numerical rules for P2.3. No ORM, no HTTP (import-linter pinned).

Precision model (documented, tested):
- Factors: exact terminating Decimals, scale <= 12, 0 < f < 10^12
  (NUMERIC(24,12); P23-01 deviation from the (18,6) rate ladder so the exact
  historical maund 37.32417216 and SI micro prefixes are representable).
- Quantities in/out: finite Decimals, scale <= 12, |q| < 10^12. Binary floats
  and booleans are rejected outright (bool is an int subclass, so it must be
  tested BEFORE int or True would silently become Decimal(1)).
- Calculation: Decimal localcontext(prec=28); NO intermediate quantize.
- One final quantize to scale 12, ROUND_HALF_EVEN. rounding_applied flags
  report where quantization changed the 28-digit intermediate.
- Positive q that quantizes to zero -> ConversionUnderflowError (never a
  silent zero). Envelope breach -> ConversionOverflowError.
- Identity (equal factors) short-circuits: exact, unrounded.
- Reverse conversion is DERIVED (q * F_s / F_t); no reverse factor is stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final

from pyrb.modules.mdm.application.uom_catalogue import (
    CANONICAL_BY_DIMENSION,
    DIMENSION_CODES,
)
from pyrb.modules.mdm.application.uom_errors import (
    ConversionOverflowError,
    ConversionUnderflowError,
    DimensionInvalidError,
    FactorInvalidError,
    QuantityInvalidError,
    UnitInvalidError,
)
from pyrb.platform.errors import AppError

CALC_PRECISION: Final = 28
RESULT_SCALE: Final = 12
ROUNDING_MODE: Final = "half_even"
_MAX_MAGNITUDE: Final = Decimal("1000000000000")
_QUANTUM: Final = Decimal("0.000000000001")
_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")


@dataclass(frozen=True)
class ConversionOutcome:
    result: Decimal
    canonical_result: Decimal
    result_rounded: bool
    canonical_rounded: bool
    scale: int
    rounding_mode: str


def require_dimension(code: Any) -> str:
    if code not in DIMENSION_CODES:
        raise DimensionInvalidError()
    return str(code)


def canonical_code_for(dimension: str) -> str:
    return CANONICAL_BY_DIMENSION[dimension]


def normalize_unit_code(value: Any) -> str:
    if not isinstance(value, str):
        raise UnitInvalidError("code must be a string.")
    cleaned = value.strip().upper()
    if not cleaned or len(cleaned) > 20 or not _CODE.match(cleaned):
        raise UnitInvalidError("code must be 1-20 characters of A-Z, 0-9, '.', '_', '/' or '-'.")
    return cleaned


def _parse_decimal(raw: Any, *, error: type[AppError], label: str) -> Decimal:
    # bool BEFORE int: isinstance(True, int) is True in Python.
    if isinstance(raw, bool):
        raise error(f"{label} must be a decimal string or integer, not a boolean.")
    if isinstance(raw, float):
        raise error(f"{label} must be a decimal string or integer, not a binary float.")
    if isinstance(raw, int):
        value = Decimal(raw)
    elif isinstance(raw, Decimal):
        value = raw
    elif isinstance(raw, str):
        try:
            value = Decimal(raw.strip())
        except InvalidOperation as exc:
            raise error(f"{label} is not a valid decimal.") from exc
    else:
        raise error(f"{label} must be a decimal string or integer.")
    if not value.is_finite():
        raise error(f"{label} must be finite (NaN/Infinity rejected).")
    # as_tuple().exponent is int | Literal['n','N','F']; is_finite() already
    # excluded the literals, but mypy cannot track that, so narrow explicitly.
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -RESULT_SCALE:
        raise error(f"{label} exceeds {RESULT_SCALE} decimal places.")
    if abs(value) >= _MAX_MAGNITUDE:
        raise error(f"{label} exceeds the numeric envelope (|x| < 10^12).")
    return value


def validate_factor(raw: Any) -> Decimal:
    value = _parse_decimal(raw, error=FactorInvalidError, label="factor")
    if value <= 0:
        raise FactorInvalidError("Factors must be strictly positive.")
    return value


def validate_quantity(raw: Any) -> Decimal:
    return _parse_decimal(raw, error=QuantityInvalidError, label="quantity")


def _quantize(value: Decimal) -> tuple[Decimal, bool]:
    """Single final quantization, envelope enforced BEFORE and AFTER.

    F3 (P23-12): quantizing a huge intermediate first raised a raw
    decimal.InvalidOperation (coefficient wider than context 28), escaping as
    a 500 instead of the coded domain error. The pre-check rejects magnitude
    up front; the post-check catches a value that ROUNDS across the boundary.
    """
    if abs(value) >= _MAX_MAGNITUDE:
        raise ConversionOverflowError()
    try:
        quantized = value.quantize(_QUANTUM, rounding=ROUND_HALF_EVEN)
    except InvalidOperation as exc:
        raise ConversionOverflowError() from exc
    if abs(quantized) >= _MAX_MAGNITUDE:
        raise ConversionOverflowError()
    return quantized, quantized != value


def convert(quantity: Decimal, factor_source: Decimal, factor_target: Decimal) -> ConversionOutcome:
    """Deterministic canonical conversion. Inputs must already be validated."""
    if factor_source <= 0 or factor_target <= 0:
        raise FactorInvalidError("Factors must be strictly positive.")
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        canonical_exact = quantity * factor_source
        if factor_source == factor_target:
            result_exact = quantity
        else:
            result_exact = canonical_exact / factor_target
        result, result_rounded = _quantize(result_exact)
        canonical, canonical_rounded = _quantize(canonical_exact)
    if quantity != 0 and result == 0:
        raise ConversionUnderflowError()
    return ConversionOutcome(
        result=result,
        canonical_result=canonical,
        result_rounded=result_rounded,
        canonical_rounded=canonical_rounded,
        scale=RESULT_SCALE,
        rounding_mode=ROUNDING_MODE,
    )
