"""P3.4 pure purchase receipt rules tests. No database, no HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from pyrb.modules.procurement.domain.errors import (
    InvalidTransitionError,
    PurchaseReceiptInvalidError,
    ReceiptOverQuantityError,
)
from pyrb.modules.procurement.domain.receipt_rules import (
    RECEIPT_STATUS_CANCELLED,
    RECEIPT_STATUS_DRAFT,
    RECEIPT_STATUS_POSTED,
    RECEIPT_STATUS_REVERSED,
    allowed_commitment_kg,
    assert_receipt_transition,
    assert_receipt_within_remaining,
    quantize_kg,
    remaining_receivable_kg,
    validate_receipt_date,
)


def test_receipt_transition_graph() -> None:
    assert_receipt_transition(RECEIPT_STATUS_DRAFT, RECEIPT_STATUS_POSTED)
    assert_receipt_transition(RECEIPT_STATUS_DRAFT, RECEIPT_STATUS_CANCELLED)
    assert_receipt_transition(RECEIPT_STATUS_POSTED, RECEIPT_STATUS_REVERSED)
    for current, target in (
        (RECEIPT_STATUS_DRAFT, RECEIPT_STATUS_REVERSED),
        (RECEIPT_STATUS_POSTED, RECEIPT_STATUS_CANCELLED),
        (RECEIPT_STATUS_CANCELLED, RECEIPT_STATUS_POSTED),
        (RECEIPT_STATUS_REVERSED, RECEIPT_STATUS_POSTED),
    ):
        with pytest.raises(InvalidTransitionError):
            assert_receipt_transition(current, target)


def test_receipt_date_defaults_today_and_rejects_future() -> None:
    today = datetime.now(UTC).date()
    assert validate_receipt_date(None) == today
    assert validate_receipt_date(today - timedelta(days=2)) == today - timedelta(days=2)
    with pytest.raises(PurchaseReceiptInvalidError):
        validate_receipt_date(today + timedelta(days=1))


def test_allowed_commitment_kg_uses_snapshot_factor_and_approved_tolerance() -> None:
    exact = allowed_commitment_kg("10000", "1")
    assert exact == Decimal("10000")
    tolerated = allowed_commitment_kg("10000", "1", tolerance_percent="2.5")
    assert tolerated == Decimal("10250.000")
    maund = allowed_commitment_kg("10", "37.32417216")
    assert maund == Decimal("373.2417216")
    with pytest.raises(PurchaseReceiptInvalidError):
        allowed_commitment_kg("10000", "1", tolerance_percent="101")
    with pytest.raises(PurchaseReceiptInvalidError):
        allowed_commitment_kg("0", "1")
    with pytest.raises(PurchaseReceiptInvalidError):
        allowed_commitment_kg("1000000", "1")


def test_remaining_quantity_prevents_over_receipt_without_rounding_up() -> None:
    allowed = allowed_commitment_kg("10000", "1")
    assert remaining_receivable_kg(allowed, Decimal("4000")) == Decimal("6000")
    assert_receipt_within_remaining(Decimal("6000"), allowed, Decimal("4000"))
    with pytest.raises(ReceiptOverQuantityError):
        assert_receipt_within_remaining(Decimal("6000.000000000001"), allowed, Decimal("4000"))
    with pytest.raises(ReceiptOverQuantityError):
        assert_receipt_within_remaining(Decimal("1"), allowed, Decimal("10000"))


def test_kg_display_quantization_is_half_even_scale_12() -> None:
    assert quantize_kg(Decimal("1.0000000000005")) == Decimal("1.000000000000")
    assert quantize_kg(Decimal("1.0000000000015")) == Decimal("1.000000000002")
    assert quantize_kg(Decimal("1.0000000000006")) == Decimal("1.000000000001")
