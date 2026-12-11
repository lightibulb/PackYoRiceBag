# P2.2 pure product rules. No database, no ORM import.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.product_errors import (
    AttributeInvalidError,
    ProductInvalidError,
    VariantInvalidError,
)
from pyrb.modules.mdm.application.product_rules import (
    MAX_CATEGORY_ANCESTORS,
    PRODUCT_TYPES,
    combination_key,
    normalize_code,
    normalize_identifier,
    normalize_product_name,
    normalized_name_key,
    validate_product_type,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  rice-01 ", "RICE-01"), ("paddy.super/a", "PADDY.SUPER/A"), ("b_2-3", "B_2-3")],
)
def test_code_normalization(raw: str, expected: str) -> None:
    assert normalize_code(raw, field="code", max_length=40, error=ProductInvalidError) == expected


@pytest.mark.parametrize("bad", ["", "   ", "has space", "rice#1", "x" * 41, None, 7, "-lead"])
def test_code_rejection(bad: object) -> None:
    with pytest.raises(ProductInvalidError):
        normalize_code(bad, field="code", max_length=40, error=ProductInvalidError)


def test_identifier_is_lowercase_snake() -> None:
    assert normalize_identifier(" Processing_Method ", field="code") == "processing_method"
    for bad in ("Bad-Code", "1abc", "", None):
        with pytest.raises(AttributeInvalidError):
            normalize_identifier(bad, field="code")


def test_product_types_are_goods_or_service_only() -> None:
    assert frozenset({"goods", "service"}) == PRODUCT_TYPES
    assert validate_product_type("goods") == "goods"
    for bad in ("raw", "wip", "finished", "reserved", "GOODS", None):
        with pytest.raises(ProductInvalidError):
            validate_product_type(bad)


def test_name_normalization_and_advisory_key() -> None:
    assert normalize_product_name("  Super   Kernel ") == "Super Kernel"
    assert normalized_name_key("Super Kernel") == "super kernel"
    with pytest.raises(ProductInvalidError):
        normalize_product_name("   ")


def test_combination_key_is_order_independent_and_requires_defining_attributes() -> None:
    a = combination_key([("grade", "a"), ("process", "sella")])
    b = combination_key([("process", "sella"), ("grade", "a")])
    assert a == b == "grade=a|process=sella"
    with pytest.raises(VariantInvalidError):
        combination_key([])
    with pytest.raises(VariantInvalidError):
        combination_key([("grade", "a"), ("grade", "b")])
    with pytest.raises(VariantInvalidError):
        combination_key([("k" * 40, "v" * 255)] * 5)


def test_category_depth_bound_is_bounded() -> None:
    assert MAX_CATEGORY_ANCESTORS == 7
