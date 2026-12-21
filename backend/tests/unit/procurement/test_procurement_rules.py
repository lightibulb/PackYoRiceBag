"""P3.1 pure procurement rules. No database, no HTTP, no optional drivers."""

from __future__ import annotations

from decimal import Decimal

import pytest

from pyrb.modules.procurement.domain.errors import (
    InsufficientAllocationError,
    InvalidTransitionError,
    PriceInvalidError,
    ProcurementInvalidError,
    QuantityInvalidError,
    UnitIncompatibleError,
)
from pyrb.modules.procurement.domain.rules import (
    CONTRACT_STATUS_APPROVED,
    CONTRACT_STATUS_CANCELLED,
    CONTRACT_STATUS_CLOSED,
    CONTRACT_STATUS_DRAFT,
    CONTRACT_STATUS_PENDING_APPROVAL,
    CONTRACT_TRANSITIONS,
    PO_STATUS_APPROVED,
    PO_STATUS_CANCELLED,
    PO_STATUS_DRAFT,
    PO_STATUS_ISSUED,
    PO_STATUS_PENDING_APPROVAL,
    PO_TRANSITIONS,
    allowed_contract_quantity,
    assert_allocation_available,
    assert_transition,
    compute_line_amount,
    convert_snapshot_quantity,
    normalize_currency,
    normalize_optional_text,
    normalize_required_text,
    sum_money,
    validate_date_order,
    validate_optional_tolerance,
    validate_positive_factor,
    validate_quantity,
    validate_unit_price,
)

MAUND = Decimal("37.32417216")


def test_normalizers_and_currency() -> None:
    assert normalize_required_text("  Paddy   seed  ", field="name", max_length=50) == "Paddy seed"
    assert normalize_optional_text("   ", field="notes", max_length=50) is None
    assert normalize_currency("pkr") == "PKR"
    with pytest.raises(ProcurementInvalidError):
        normalize_currency("rupees")
    with pytest.raises(ProcurementInvalidError):
        normalize_required_text("   ", field="name", max_length=50)
    with pytest.raises(ProcurementInvalidError):
        normalize_optional_text("x" * 51, field="notes", max_length=50)


def test_decimal_validators_reject_floats_bools_negatives_and_scale() -> None:
    assert validate_quantity("12.500") == Decimal("12.500")
    assert validate_unit_price("4000.123456") == Decimal("4000.123456")
    assert validate_positive_factor("37.32417216") == MAUND
    for bad in (0, -1, "0", "-0.001"):
        with pytest.raises(QuantityInvalidError):
            validate_quantity(bad)
    for bad in (1.5, True, "1.2345", "0", "NaN", "Infinity"):
        with pytest.raises(QuantityInvalidError):
            validate_quantity(bad)
    for bad in (1.5, False, "1.1234567", "0"):
        with pytest.raises(PriceInvalidError):
            validate_unit_price(bad)
    with pytest.raises(ProcurementInvalidError):
        validate_positive_factor(0)
    with pytest.raises(ProcurementInvalidError):
        validate_positive_factor(True)


def test_tolerance_and_date_order_validation() -> None:
    assert validate_optional_tolerance(None) is None
    assert validate_optional_tolerance("5.000000") == Decimal("5.000000")
    with pytest.raises(ProcurementInvalidError):
        validate_optional_tolerance("100.000001")
    with pytest.raises(ProcurementInvalidError):
        validate_optional_tolerance("-1")
    validate_date_order(None, None)
    validate_date_order("2026-01-01", "2026-01-01")
    from datetime import date

    with pytest.raises(ProcurementInvalidError):
        validate_date_order(date(2026, 2, 1), date(2026, 1, 1))


def test_price_per_40kg_and_kg_order_exact_calculation() -> None:
    # 100 kg at PKR 4,000 per 40 kg == PKR 10,000.00 exactly.
    amount, trace = compute_line_amount(
        Decimal("100"),
        Decimal("1"),
        Decimal("40"),
        Decimal("1"),
        Decimal("4000"),
    )
    assert amount == Decimal("10000.00")
    assert trace["line_amount"] == "10000.00"
    assert trace["quantity_in_price_basis"] == "100"
    assert trace["rounding_mode"] == "half_even"
    assert trace["scale"] == "2"


def test_price_per_maund_uses_configured_factor_not_hardcoded_mass() -> None:
    # 2 maunds at PKR 10,000 per maund = PKR 20,000.00.
    amount, _ = compute_line_amount(
        Decimal("2"),
        MAUND,
        Decimal("1"),
        MAUND,
        Decimal("10000"),
    )
    assert amount == Decimal("20000.00")
    # Same quantity in kg priced per maund uses the configured factor.
    kg_amount, _ = compute_line_amount(
        Decimal("74.64834432"),
        Decimal("1"),
        Decimal("1"),
        MAUND,
        Decimal("10000"),
    )
    assert kg_amount == Decimal("20000.00")


def test_final_money_rounding_is_half_even_and_intermediate_not_rounded() -> None:
    # 1 / 8 = 0.125 -> HALF_EVEN to 2dp is 0.12 (tie to even).
    amount, trace = compute_line_amount(
        Decimal("1"), Decimal("1"), Decimal("8"), Decimal("1"), Decimal("1")
    )
    assert amount == Decimal("0.12")
    assert trace["unrounded_amount"].startswith("0.125")
    with pytest.raises(PriceInvalidError):
        compute_line_amount(
            Decimal("999999999999"),
            Decimal("1"),
            Decimal("1"),
            Decimal("1"),
            Decimal("999999999999"),
        )


def test_sum_money_quantizes_total_once() -> None:
    assert sum_money([Decimal("10.00"), Decimal("2.50")]) == Decimal("12.50")
    with pytest.raises(PriceInvalidError):
        sum_money([Decimal("-1.00")])


def test_historical_conversion_snapshot_ignores_future_factor_changes() -> None:
    # Order 2 maunds expressed in kg uses the snapshotted old maund factor.
    converted_old = convert_snapshot_quantity(Decimal("2"), MAUND, Decimal("1"))
    assert converted_old == Decimal("74.648344320000")
    # If the organization later redefines MAUND to 40 kg, an old snapshot still
    # converts with the stored factor MAUND, not the new 40.
    assert converted_old != convert_snapshot_quantity(Decimal("2"), Decimal("40"), Decimal("1"))
    with pytest.raises(QuantityInvalidError):
        convert_snapshot_quantity(Decimal("0.000000000001"), Decimal("1"), Decimal("1000000000"))


def test_allocation_prevention_and_explicit_tolerance() -> None:
    assert_allocation_available(Decimal("10000"), None, Decimal("0"), Decimal("8000"))
    with pytest.raises(InsufficientAllocationError):
        assert_allocation_available(Decimal("10000"), None, Decimal("8000"), Decimal("8000"))
    # 50% explicit tolerance allows 15,000 kg total.
    assert allowed_contract_quantity(Decimal("10000"), Decimal("50")) == Decimal("15000")
    assert_allocation_available(Decimal("10000"), Decimal("50"), Decimal("8000"), Decimal("7000"))
    with pytest.raises(InsufficientAllocationError):
        assert_allocation_available(
            Decimal("10000"), Decimal("50"), Decimal("8000"), Decimal("7001")
        )
    # Reducing contracted quantity below consumed allocation fails the check.
    with pytest.raises(InsufficientAllocationError):
        assert_allocation_available(Decimal("5000"), None, Decimal("8000"), Decimal("0"))


def test_contract_and_purchase_order_transitions() -> None:
    assert_transition(CONTRACT_STATUS_DRAFT, CONTRACT_STATUS_PENDING_APPROVAL, CONTRACT_TRANSITIONS)
    assert_transition(
        CONTRACT_STATUS_PENDING_APPROVAL, CONTRACT_STATUS_APPROVED, CONTRACT_TRANSITIONS
    )
    assert_transition(CONTRACT_STATUS_APPROVED, CONTRACT_STATUS_CLOSED, CONTRACT_TRANSITIONS)
    assert_transition(CONTRACT_STATUS_DRAFT, CONTRACT_STATUS_DRAFT, CONTRACT_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(CONTRACT_STATUS_DRAFT, CONTRACT_STATUS_APPROVED, CONTRACT_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(CONTRACT_STATUS_CLOSED, CONTRACT_STATUS_CANCELLED, CONTRACT_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(CONTRACT_STATUS_CANCELLED, CONTRACT_STATUS_DRAFT, CONTRACT_TRANSITIONS)

    assert_transition(PO_STATUS_DRAFT, PO_STATUS_PENDING_APPROVAL, PO_TRANSITIONS)
    assert_transition(PO_STATUS_PENDING_APPROVAL, PO_STATUS_APPROVED, PO_TRANSITIONS)
    assert_transition(PO_STATUS_APPROVED, PO_STATUS_ISSUED, PO_TRANSITIONS)
    assert_transition(PO_STATUS_ISSUED, PO_STATUS_CANCELLED, PO_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(PO_STATUS_DRAFT, PO_STATUS_ISSUED, PO_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(PO_STATUS_CANCELLED, PO_STATUS_APPROVED, PO_TRANSITIONS)


def test_unit_incompatible_error_contract() -> None:
    assert UnitIncompatibleError.status_code == 422
