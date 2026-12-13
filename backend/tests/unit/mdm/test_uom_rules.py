# P2.3 pure validation rules. No database.
from __future__ import annotations

from decimal import Decimal

import pytest

from pyrb.modules.mdm.application.uom_errors import (
    DimensionInvalidError,
    FactorInvalidError,
    QuantityInvalidError,
    UnitInvalidError,
)
from pyrb.modules.mdm.application.uom_rules import (
    normalize_unit_code,
    require_dimension,
    validate_factor,
    validate_quantity,
)


def test_dimension_catalogue_controlled() -> None:
    assert require_dimension("mass") == "mass"
    for bad in ("weight", "MASS", "", None):
        with pytest.raises(DimensionInvalidError):
            require_dimension(bad)


@pytest.mark.parametrize(
    ("raw", "expected"), [(" maund ", "MAUND"), ("bag-50", "BAG-50"), ("seer.local", "SEER.LOCAL")]
)
def test_unit_code_normalization(raw: str, expected: str) -> None:
    assert normalize_unit_code(raw) == expected


@pytest.mark.parametrize("bad", ["", "  ", "has space", "x" * 21, "bad%", None, 7, "-lead"])
def test_unit_code_rejection(bad: object) -> None:
    with pytest.raises(UnitInvalidError):
        normalize_unit_code(bad)


@pytest.mark.parametrize("raw", ["37.32417216", "0.000001", "1000", 100, Decimal("0.5")])
def test_valid_factors(raw: object) -> None:
    assert validate_factor(raw) > 0


@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "-1",
        "1e-13",
        "0.0000000000001",
        "1000000000000",
        "NaN",
        "Infinity",
        0.5,
        True,
        None,
        "abc",
    ],
)
def test_invalid_factors(raw: object) -> None:
    with pytest.raises(FactorInvalidError):
        validate_factor(raw)


@pytest.mark.parametrize("raw", ["0", "-5.25", "1e-12", 3, Decimal("0.001")])
def test_valid_quantities(raw: object) -> None:
    validate_quantity(raw)


@pytest.mark.parametrize(
    "raw", ["NaN", "Infinity", "-Infinity", "1e-13", "1000000000000", 0.1, True, None, "x"]
)
def test_invalid_quantities(raw: object) -> None:
    with pytest.raises(QuantityInvalidError):
        validate_quantity(raw)
