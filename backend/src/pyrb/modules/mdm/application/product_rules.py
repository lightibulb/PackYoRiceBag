"""Pure product catalogue rules (P2.2). No SQLAlchemy, no FastAPI, no
infrastructure. Pinned by the mdm-rules-purity import-linter contract.

Reuses P2.1 text normalizers rather than duplicating them.

BOUNDARIES:
- product_type classifies WHAT something is (goods|service). Process stage,
  inventory condition, ownership, reservation and valuation are NOT product
  states (P0.1 D7) and must never be modelled here.
- Units of measurement are deliberately absent. P2.3 owns UoM; no unit token,
  conversion factor or dimension is invented here.
- Decimal values use NUMERIC(18,6) scale semantics (P0.3 D4 rates/percentages).
  Floats are never accepted for decimal attribute values.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from pyrb.modules.mdm.application.product_errors import (
    AttributeInvalidError,
    AttributeValueInvalidError,
    CategoryInvalidError,
    ProductInvalidError,
    VariantInvalidError,
)
from pyrb.modules.mdm.application.rules import normalize_required_text
from pyrb.platform.errors import AppError

PRODUCT_TYPE_GOODS: Final = "goods"
PRODUCT_TYPE_SERVICE: Final = "service"
PRODUCT_TYPES: Final = frozenset({PRODUCT_TYPE_GOODS, PRODUCT_TYPE_SERVICE})

VALUE_TYPE_TEXT: Final = "text"
VALUE_TYPE_DECIMAL: Final = "decimal"
VALUE_TYPE_INTEGER: Final = "integer"
VALUE_TYPE_BOOLEAN: Final = "boolean"
VALUE_TYPE_ENUM: Final = "enum"
VALUE_TYPES: Final = frozenset(
    {VALUE_TYPE_TEXT, VALUE_TYPE_DECIMAL, VALUE_TYPE_INTEGER, VALUE_TYPE_BOOLEAN, VALUE_TYPE_ENUM}
)
RANGED_VALUE_TYPES: Final = frozenset({VALUE_TYPE_DECIMAL, VALUE_TYPE_INTEGER})

MAX_CATEGORY_ANCESTORS: Final = 7  # 8 levels including the node; matches trigger
MAX_COMBINATION_KEY_LENGTH: Final = 1000
MAX_TEXT_VALUE_LENGTH: Final = 255

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")
_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class AttributeValue:
    """One typed value plus its canonical dedupe token."""

    value_text: str | None
    value_decimal: Decimal | None
    value_integer: int | None
    value_boolean: bool | None
    value_enum: str | None
    token: str


def normalize_code(value: Any, *, field: str, max_length: int, error: type[AppError]) -> str:
    """Trim, uppercase, restrict charset. Org-scoped uniqueness is a DB constraint."""
    if not isinstance(value, str):
        raise error(f"{field} must be a string.")
    cleaned = value.strip().upper()
    if not cleaned or len(cleaned) > max_length or not _CODE.match(cleaned):
        raise error(f"{field} must be 1-{max_length} characters of A-Z, 0-9, '.', '_', '/' or '-'.")
    return cleaned


def normalize_identifier(value: Any, *, field: str, max_length: int = 40) -> str:
    """Lowercase snake identifier. Used in combination keys, so it is immutable."""
    if not isinstance(value, str):
        raise AttributeInvalidError(f"{field} must be a string.")
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > max_length or not _IDENTIFIER.match(cleaned):
        raise AttributeInvalidError(f"{field} must be lowercase letters, digits or underscores.")
    return cleaned


def normalize_product_name(value: Any) -> str:
    return normalize_required_text(value, field="name", max_length=255, error=ProductInvalidError)


def normalize_category_name(value: Any) -> str:
    return normalize_required_text(value, field="name", max_length=255, error=CategoryInvalidError)


def normalized_name_key(name: str) -> str:
    """Advisory duplicate-detection key. Display case is preserved."""
    return name.casefold()


def validate_product_type(product_type: Any) -> str:
    if product_type not in PRODUCT_TYPES:
        raise ProductInvalidError("product_type must be 'goods' or 'service'.")
    return str(product_type)


def validate_value_type(value_type: Any) -> str:
    if value_type not in VALUE_TYPES:
        raise AttributeInvalidError("Unsupported attribute value_type.")
    return str(value_type)


def normalize_options(value_type: str, options: Any) -> list[dict[str, str]] | None:
    """Controlled enumeration. Options are append-only after creation (DB trigger)."""
    if value_type != VALUE_TYPE_ENUM:
        if options is not None:
            raise AttributeInvalidError("options are only valid for enum attributes.")
        return None
    if not isinstance(options, list) or not options:
        raise AttributeInvalidError("An enum attribute requires a non-empty options list.")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in options:
        if not isinstance(item, dict) or "code" not in item:
            raise AttributeInvalidError("Each option requires a code.")
        code = normalize_identifier(item["code"], field="option code")
        if code in seen:
            raise AttributeInvalidError("Duplicate option code.")
        seen.add(code)
        label = normalize_required_text(
            item.get("label", code),
            field="option label",
            max_length=255,
            error=AttributeInvalidError,
        )
        out.append({"code": code, "label": label})
    return out


def merge_options(existing: Sequence[dict[str, str]], additions: Any) -> list[dict[str, str]]:
    """Append-only merge. Removing an option would invalidate persisted values."""
    merged = list(existing)
    known = {o["code"] for o in merged}
    for item in normalize_options(VALUE_TYPE_ENUM, additions) or []:
        if item["code"] not in known:
            known.add(item["code"])
            merged.append(item)
    return merged


def validate_range(
    value_type: str, min_value: Any, max_value: Any
) -> tuple[Decimal | None, Decimal | None]:
    if value_type not in RANGED_VALUE_TYPES:
        if min_value is not None or max_value is not None:
            raise AttributeInvalidError("min_value/max_value only apply to decimal or integer.")
        return None, None
    lo = _to_decimal(min_value) if min_value is not None else None
    hi = _to_decimal(max_value) if max_value is not None else None
    if lo is not None and hi is not None and lo > hi:
        raise AttributeInvalidError("min_value must not exceed max_value.")
    return lo, hi


def _to_decimal(raw: Any) -> Decimal:
    if isinstance(raw, bool):
        raise AttributeValueInvalidError("A boolean is not a decimal value.")
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise AttributeValueInvalidError("Value is not a valid decimal.") from exc


def _canonical_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")


def normalize_attribute_value(
    *,
    value_type: str,
    raw: Any,
    option_codes: Sequence[str],
    min_value: Decimal | None,
    max_value: Decimal | None,
) -> AttributeValue:
    """Validate one value against its definition and produce a dedupe token."""
    if value_type == VALUE_TYPE_TEXT:
        text = normalize_required_text(
            raw,
            field="value",
            max_length=MAX_TEXT_VALUE_LENGTH,
            error=AttributeValueInvalidError,
        )
        return AttributeValue(text, None, None, None, None, text.casefold())
    if value_type == VALUE_TYPE_DECIMAL:
        number = _to_decimal(raw)
        _check_range(number, min_value, max_value)
        return AttributeValue(None, number, None, None, None, _canonical_decimal(number))
    if value_type == VALUE_TYPE_INTEGER:
        if isinstance(raw, bool):
            raise AttributeValueInvalidError("A boolean is not an integer value.")
        if isinstance(raw, int):
            number_int = raw
        elif isinstance(raw, str) and raw.strip().lstrip("-").isdigit():
            number_int = int(raw.strip())
        else:
            raise AttributeValueInvalidError("Value is not a valid integer.")
        _check_range(Decimal(number_int), min_value, max_value)
        return AttributeValue(None, None, number_int, None, None, str(number_int))
    if value_type == VALUE_TYPE_BOOLEAN:
        if not isinstance(raw, bool):
            raise AttributeValueInvalidError("Value must be a boolean.")
        return AttributeValue(None, None, None, raw, None, "true" if raw else "false")
    if value_type == VALUE_TYPE_ENUM:
        if not isinstance(raw, str):
            raise AttributeValueInvalidError("An enum value must be an option code string.")
        code = raw.strip().lower()
        if code not in option_codes:
            raise AttributeValueInvalidError("Value is not an allowed option.")
        return AttributeValue(None, None, None, None, code, code)
    raise AttributeInvalidError("Unsupported attribute value_type.")


def _check_range(number: Decimal, min_value: Decimal | None, max_value: Decimal | None) -> None:
    if min_value is not None and number < min_value:
        raise AttributeValueInvalidError("Value is below the permitted minimum.")
    if max_value is not None and number > max_value:
        raise AttributeValueInvalidError("Value is above the permitted maximum.")


def combination_key(items: Sequence[tuple[str, str]]) -> str:
    """Deterministic identity of a variant's DEFINING attributes.

    Requires at least one defining attribute: a variant that distinguishes
    nothing is not a variant. Immutable once persisted (DB trigger).
    """
    if not items:
        raise VariantInvalidError("A variant requires at least one variant-defining attribute.")
    ordered = sorted(items, key=lambda pair: pair[0])
    codes = [code for code, _ in ordered]
    if len(codes) != len(set(codes)):
        raise VariantInvalidError("Duplicate variant-defining attribute.")
    key = "|".join(f"{code}={token}" for code, token in ordered)
    if len(key) > MAX_COMBINATION_KEY_LENGTH:
        raise VariantInvalidError("Variant attribute combination is too long.")
    return key
