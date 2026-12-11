# P2.2 typed attribute validation. No database.
from __future__ import annotations

from decimal import Decimal

import pytest

from pyrb.modules.mdm.application.product_errors import (
    AttributeInvalidError,
    AttributeValueInvalidError,
)
from pyrb.modules.mdm.application.product_rules import (
    VALUE_TYPES,
    merge_options,
    normalize_attribute_value,
    normalize_options,
    validate_range,
    validate_value_type,
)


def test_value_types_are_controlled() -> None:
    assert frozenset({"text", "decimal", "integer", "boolean", "enum"}) == VALUE_TYPES
    assert validate_value_type("decimal") == "decimal"
    with pytest.raises(AttributeInvalidError):
        validate_value_type("json")


def test_enum_options_are_normalized_and_unique() -> None:
    opts = normalize_options("enum", [{"code": " Steam "}, {"code": "sella", "label": "Sella"}])
    assert opts == [{"code": "steam", "label": "steam"}, {"code": "sella", "label": "Sella"}]
    with pytest.raises(AttributeInvalidError):
        normalize_options("enum", [{"code": "a"}, {"code": "A"}])
    with pytest.raises(AttributeInvalidError):
        normalize_options("enum", [])
    with pytest.raises(AttributeInvalidError):
        normalize_options("text", [{"code": "a"}])
    assert normalize_options("text", None) is None


def test_options_merge_is_append_only() -> None:
    existing = [{"code": "raw", "label": "Raw"}]
    merged = merge_options(existing, [{"code": "steam"}, {"code": "raw"}])
    assert [o["code"] for o in merged] == ["raw", "steam"]


def test_ranges_only_apply_to_numeric_types() -> None:
    lo, hi = validate_range("decimal", "0", "100")
    assert lo == Decimal("0") and hi == Decimal("100")
    with pytest.raises(AttributeInvalidError):
        validate_range("decimal", "10", "1")
    with pytest.raises(AttributeInvalidError):
        validate_range("text", "1", "2")
    assert validate_range("boolean", None, None) == (None, None)


def test_decimal_value_is_decimal_and_canonicalized() -> None:
    v = normalize_attribute_value(
        value_type="decimal",
        raw="5.00",
        option_codes=[],
        min_value=Decimal("0"),
        max_value=Decimal("100"),
    )
    assert v.value_decimal == Decimal("5.00") and v.token == "5"
    assert v.value_text is None and v.value_integer is None
    with pytest.raises(AttributeValueInvalidError):
        normalize_attribute_value(
            value_type="decimal", raw=True, option_codes=[], min_value=None, max_value=None
        )
    with pytest.raises(AttributeValueInvalidError):
        normalize_attribute_value(
            value_type="decimal",
            raw="101",
            option_codes=[],
            min_value=None,
            max_value=Decimal("100"),
        )


def test_integer_boolean_text_enum_values() -> None:
    i = normalize_attribute_value(
        value_type="integer", raw=5, option_codes=[], min_value=None, max_value=None
    )
    assert i.value_integer == 5 and i.token == "5"
    b = normalize_attribute_value(
        value_type="boolean", raw=False, option_codes=[], min_value=None, max_value=None
    )
    assert b.value_boolean is False and b.token == "false"
    t = normalize_attribute_value(
        value_type="text",
        raw="  Super  Kernel ",
        option_codes=[],
        min_value=None,
        max_value=None,
    )
    assert t.value_text == "Super Kernel" and t.token == "super kernel"
    e = normalize_attribute_value(
        value_type="enum",
        raw=" SELLA ",
        option_codes=["sella"],
        min_value=None,
        max_value=None,
    )
    assert e.value_enum == "sella"
    with pytest.raises(AttributeValueInvalidError):
        normalize_attribute_value(
            value_type="enum",
            raw="golden",
            option_codes=["sella"],
            min_value=None,
            max_value=None,
        )
    with pytest.raises(AttributeValueInvalidError):
        normalize_attribute_value(
            value_type="integer", raw=True, option_codes=[], min_value=None, max_value=None
        )
