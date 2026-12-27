"""P3.4 pure inventory rules tests. No database, no HTTP."""

from __future__ import annotations

from decimal import Decimal

import pytest

from pyrb.modules.inventory.domain.errors import (
    InventoryInvalidError,
    InventoryQuantityUnavailableError,
)
from pyrb.modules.inventory.domain.rules import (
    MOVEMENT_KIND_RECEIPT,
    MOVEMENT_KIND_REVERSAL,
    assert_balance_available,
    quantize_quantity,
    signed_movement_quantity,
    validate_positive_quantity,
)


def test_validate_positive_quantity_accepts_decimal_strings_and_scale_12() -> None:
    assert validate_positive_quantity("10000.000000000001") == Decimal("10000.000000000001")
    assert validate_positive_quantity(5) == Decimal("5")


@pytest.mark.parametrize(
    "bad",
    [True, False, 1.5, "0", "-1", "NaN", "Infinity", "1.0000000000001", 10**13, "1000000"],
)
def test_validate_positive_quantity_rejects_invalid_values(bad) -> None:
    with pytest.raises(InventoryInvalidError):
        validate_positive_quantity(bad)


def test_signed_movement_quantity_and_quantization() -> None:
    assert signed_movement_quantity(MOVEMENT_KIND_RECEIPT, Decimal("10")) == Decimal("10")
    assert signed_movement_quantity(MOVEMENT_KIND_REVERSAL, Decimal("10")) == Decimal("-10")
    assert quantize_quantity(Decimal("1.0000000000005")) == Decimal("1.000000000000")
    assert quantize_quantity(Decimal("1.0000000000015")) == Decimal("1.000000000002")
    with pytest.raises(InventoryInvalidError):
        signed_movement_quantity("unknown", Decimal("1"))


def test_balance_availability_respects_reserved_quantity() -> None:
    assert_balance_available(Decimal("100"), Decimal("20"), Decimal("80"))
    with pytest.raises(InventoryQuantityUnavailableError):
        assert_balance_available(Decimal("100"), Decimal("20"), Decimal("81"))
    with pytest.raises(InventoryQuantityUnavailableError):
        assert_balance_available(Decimal("0"), Decimal("0"), Decimal("1"))
