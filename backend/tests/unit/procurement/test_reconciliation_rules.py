"""Pure P3.5 reconciliation calculation engine tests. No database."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from pyrb.modules.procurement.domain.errors import (
    InvalidTransitionError,
    ReconciliationPricingInvalidError,
)
from pyrb.modules.procurement.domain.reconciliation_rules import (
    DISCREPANCY_CONTRACT_PRICE_MISMATCH,
    DISCREPANCY_DUPLICATE_DEDUCTION,
    DISCREPANCY_OVER_RECEIPT,
    DISCREPANCY_OVER_RECEIPT_WITHIN_TOLERANCE,
    DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
    DISCREPANCY_REVERSED_RECEIPT_EXCLUDED,
    DISCREPANCY_SOURCE_EVIDENCE_INVALID,
    DISCREPANCY_UNDER_RECEIPT,
    DISCREPANCY_UNIT_CONVERSION_INVALID,
    LINE_SOURCE_CONTRACT,
    LINE_SOURCE_PURCHASE_ORDER,
    RECONCILIATION_STATUS_APPROVED,
    RECONCILIATION_STATUS_CALCULATED,
    RECONCILIATION_STATUS_CANCELLED,
    RECONCILIATION_STATUS_DRAFT,
    RECONCILIATION_STATUS_SUPERSEDED,
    SETTLEMENT_STATUS_CANCELLED,
    SETTLEMENT_STATUS_PREPARED,
    SEVERITY_BLOCKING,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    UPSTREAM_CORRECTION_REQUIRED_TYPES,
    LineTerms,
    ReceiptFact,
    calculate_reconciliation,
    compute_payable_amount,
    reconcile_transition,
    requires_upstream_correction,
    settlement_transition,
)
from pyrb.platform.ids import uuid7

TODAY = datetime.now(UTC).date()


def _line(
    *,
    line_type=LINE_SOURCE_PURCHASE_ORDER,
    quantity="10000",
    unit_factor="1",
    basis_qty="1",
    basis_factor="1",
    price="100",
    tolerance=None,
    dimension="mass",
    currency="PKR",
    product_id=None,
    contract_line_id=None,
) -> LineTerms:
    line_id = uuid7()
    product_id = product_id or uuid7()
    contract_line_id = contract_line_id
    po_line_id = line_id if line_type == LINE_SOURCE_PURCHASE_ORDER else None
    contract_line_id = line_id if line_type == LINE_SOURCE_CONTRACT else contract_line_id
    return LineTerms(
        line_type=line_type,
        line_id=line_id,
        line_number=1,
        contract_line_id=contract_line_id,
        purchase_order_line_id=po_line_id,
        product_id=product_id,
        product_variant_id=None,
        contracted_quantity=Decimal(quantity),
        unit_id=uuid7(),
        unit_code_snapshot="KG" if unit_factor == "1" else "MAUND",
        unit_factor_snapshot=Decimal(unit_factor),
        price_basis_quantity=Decimal(basis_qty),
        price_basis_unit_id=uuid7(),
        price_basis_unit_code_snapshot="KG" if basis_factor == "1" else "MAUND",
        price_basis_unit_factor_snapshot=Decimal(basis_factor),
        dimension_code=dimension,
        unit_price=Decimal(price),
        quantity_tolerance_percent=None if tolerance is None else Decimal(tolerance),
        currency=currency,
    )


def _snapshot(
    *,
    physical="10000",
    adjusted="9700",
    deduction="300",
    outcome="accepted",
    rule_key="policy:moisture",
    duplicate_rule=False,
) -> dict:
    lines = [
        {
            "sequence_no": 1,
            "rule_key": rule_key,
            "policy_id": str(uuid7()),
            "policy_code": "MOIST",
            "policy_version": 1,
            "policy_type": "moisture_direct_percentage_point",
            "parameter_id": str(uuid7()),
            "calculation_basis": "original_net_load",
            "basis_quantity": physical,
            "unrounded_amount": deduction,
            "deduction_amount": deduction,
            "explanation": "Approved moisture deduction",
            "affects": "commercial_quantity",
        }
    ]
    if duplicate_rule:
        lines.append(dict(lines[0], sequence_no=2))
    return {
        "outcome": outcome,
        "evaluation_id": str(uuid7()),
        "physical_net_load": physical,
        "quality_adjusted_quantity": adjusted,
        "total_deduction": deduction,
        "deduction_lines": lines,
    }


def _receipt(
    line: LineTerms,
    *,
    receipt_id=None,
    status="posted",
    physical="10000",
    inventory=None,
    adjusted=None,
    snapshot=None,
    valid=True,
    ticket_physical=None,
    decision_outcome=None,
    supplier_id=None,
    product_id=None,
    unit_code="KG",
    receipt_number="PR-2026-000001",
):
    physical_d = Decimal(physical)
    adjusted_d = Decimal(adjusted) if adjusted is not None else Decimal("9700")
    snapshot = snapshot or _snapshot()
    return ReceiptFact(
        receipt_id=receipt_id or uuid7(),
        receipt_number=receipt_number,
        receipt_date=TODAY,
        status=status,
        supplier_party_id=supplier_id or uuid7(),
        product_id=product_id or line.product_id,
        product_variant_id=None,
        contract_id=None,
        purchase_order_id=None,
        purchase_order_line_id=line.purchase_order_line_id,
        contract_line_id=line.contract_line_id,
        unit_code=unit_code,
        physical_quantity=physical_d,
        inventory_quantity=physical_d if inventory is None else Decimal(inventory),
        quality_adjusted_quantity=adjusted_d,
        quality_snapshot=snapshot,
        ticket_physical_quantity=physical_d
        if ticket_physical is None
        else Decimal(ticket_physical),
        ticket_status="finalized",
        ticket_voided=False,
        decision_outcome=decision_outcome or snapshot.get("outcome"),
        decision_authoritative=True,
        evaluation_physical_net_load=Decimal(snapshot.get("physical_net_load", physical)),
        evaluation_quality_adjusted_quantity=Decimal(
            snapshot.get("quality_adjusted_quantity", adjusted)
        ),
        source_evidence_valid=valid,
    )


def _calc(lines, receipts, **kwargs):
    supplier = kwargs.pop("supplier_party_id", None)
    if supplier is None:
        supplier = receipts[0].supplier_party_id if receipts else uuid7()
    return calculate_reconciliation(
        lines=lines,
        receipts=receipts,
        supplier_party_id=supplier,
        currency=kwargs.pop("currency", "PKR"),
        **kwargs,
    )


def test_physical_quantity_remains_distinct_from_commercial_payable_quantity() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    row = result.lines[0]
    # Critical example: 10,000 kg physical, 9,700 kg commercial payable.
    assert row.contracted_quantity_kg == Decimal("10000.000000000000")
    assert row.weighed_quantity_kg == Decimal("10000.000000000000")
    assert row.inspected_quantity_kg == Decimal("10000.000000000000")
    assert row.accepted_physical_quantity_kg == Decimal("10000.000000000000")
    assert row.posted_inventory_quantity_kg == Decimal("10000.000000000000")
    assert row.commercial_payable_quantity_kg == Decimal("9700.000000000000")
    assert row.quality_deduction_quantity_kg == Decimal("300.000000000000")
    assert row.gross_commercial_amount == Decimal("1000000.00")
    assert row.approved_adjustment_amount == Decimal("30000.00")
    assert row.proposed_payable_amount == Decimal("970000.00")
    assert result.proposed_payable_amount == Decimal("970000.00")
    assert len(result.adjustments) == 1
    assert result.adjustments[0].deduction_quantity == Decimal("300")
    # Inventory quantity was not reduced by the quality deduction.
    assert result.receipts[0].posted_inventory_quantity_kg == Decimal("10000.000000000000")
    # Quality deduction is applied exactly once, not deducted again from 9,700.
    assert result.proposed_payable_amount == Decimal("970000.00")


def test_repeated_calculation_is_deterministic() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    first = _calc([line], [receipt], supplier_party_id=supplier)
    second = _calc([line], [receipt], supplier_party_id=supplier)
    assert first.source_fingerprint == second.source_fingerprint
    assert first.lines == second.lines
    assert first.discrepancies == second.discrepancies
    assert first.proposed_payable_amount == second.proposed_payable_amount


def test_maund_pricing_conversion_and_rounding_boundary() -> None:
    line = _line(
        line_type=LINE_SOURCE_CONTRACT,
        quantity="300",
        unit_factor="37.32417216",
        basis_qty="1",
        basis_factor="37.32417216",
        price="4500",
    )
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=supplier,
        physical="10000",
        adjusted="10000",
        snapshot=_snapshot(physical="10000", adjusted="10000", deduction="0"),
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    row = result.lines[0]
    # 10,000 kg / 37.32417216 = 267.923... maunds * 4500 rounds half-even to 2dp.
    assert row.proposed_payable_amount == Decimal("1205653.00")
    assert row.contracted_quantity_kg == Decimal("11197.251648000000")
    assert row.outstanding_quantity_kg == Decimal("1197.251648000000")


def test_compute_payable_amount_zero_quantity_and_half_even() -> None:
    zero, _ = compute_payable_amount(
        Decimal("0"),
        price_basis_quantity=Decimal("1"),
        price_basis_unit_factor=Decimal("1"),
        unit_price=Decimal("100"),
    )
    assert zero == Decimal("0.00")
    # 0.005 rounds to 0.00 (half-even), 0.015 rounds to 0.02 (half-even).
    first, _ = compute_payable_amount(
        Decimal("0.005"),
        price_basis_quantity=Decimal("1"),
        price_basis_unit_factor=Decimal("1"),
        unit_price=Decimal("1"),
    )
    second, _ = compute_payable_amount(
        Decimal("0.015"),
        price_basis_quantity=Decimal("1"),
        price_basis_unit_factor=Decimal("1"),
        unit_price=Decimal("1"),
    )
    assert first == Decimal("0.00")
    assert second == Decimal("0.02")


def test_multiple_partial_deliveries_aggregate_without_double_counting() -> None:
    line = _line(quantity="25000", price="100")
    supplier = uuid7()
    first = _receipt(
        line,
        supplier_id=supplier,
        physical="10000",
        adjusted="9700",
        snapshot=_snapshot(),
        receipt_number="PR-2026-000001",
    )
    second = _receipt(
        line,
        supplier_id=supplier,
        physical="5000",
        adjusted="4900",
        snapshot=_snapshot(
            physical="5000", adjusted="4900", deduction="100", rule_key="policy:moisture-2"
        ),
        receipt_number="PR-2026-000002",
    )
    result = _calc([line], [first, second], supplier_party_id=supplier)
    row = result.lines[0]
    assert row.posted_inventory_quantity_kg == Decimal("15000.000000000000")
    assert row.commercial_payable_quantity_kg == Decimal("14600.000000000000")
    assert row.proposed_payable_amount == Decimal("1460000.00")
    assert row.remaining_contractual_quantity_kg == Decimal("10000.000000000000")
    assert row.outstanding_quantity_kg == Decimal("10000.000000000000")
    assert {d.discrepancy_type for d in result.discrepancies} == {DISCREPANCY_UNDER_RECEIPT}
    assert result.discrepancies[0].severity == SEVERITY_WARNING


def test_under_receipt_is_warning_and_preserves_outstanding_quantity() -> None:
    line = _line(quantity="25000")
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    row = result.lines[0]
    assert row.outstanding_quantity_kg == Decimal("15000.000000000000")
    assert row.remaining_contractual_quantity_kg == Decimal("15000.000000000000")
    under = [d for d in result.discrepancies if d.discrepancy_type == DISCREPANCY_UNDER_RECEIPT]
    assert len(under) == 1
    assert under[0].severity == SEVERITY_WARNING
    assert under[0].expected_value == "25000.000000000000"
    assert under[0].actual_value == "10000.000000000000"
    assert under[0].difference == "15000.000000000000"


def test_over_receipt_within_tolerance_is_warning_and_beyond_tolerance_is_blocking() -> None:
    line = _line(line_type=LINE_SOURCE_CONTRACT, quantity="10000", tolerance="2")
    supplier = uuid7()
    within = _receipt(
        line,
        supplier_id=supplier,
        physical="10100",
        adjusted="10100",
        snapshot=_snapshot(physical="10100", adjusted="10100", deduction="0"),
    )
    result = _calc([line], [within], supplier_party_id=supplier)
    warning = [
        d
        for d in result.discrepancies
        if d.discrepancy_type == DISCREPANCY_OVER_RECEIPT_WITHIN_TOLERANCE
    ]
    assert len(warning) == 1
    assert warning[0].severity == SEVERITY_WARNING
    assert result.lines[0].over_received_quantity_kg == Decimal("100.000000000000")
    assert result.lines[0].remaining_contractual_quantity_kg == Decimal("100.000000000000")

    second_line = _line(line_type=LINE_SOURCE_CONTRACT, quantity="10000", tolerance="2")
    supplier2 = uuid7()
    beyond = _receipt(
        second_line,
        supplier_id=supplier2,
        physical="10300",
        adjusted="10300",
        snapshot=_snapshot(physical="10300", adjusted="10300", deduction="0"),
    )
    blocked = _calc([second_line], [beyond], supplier_party_id=supplier2)
    over = [d for d in blocked.discrepancies if d.discrepancy_type == DISCREPANCY_OVER_RECEIPT]
    assert len(over) == 1
    assert over[0].severity == SEVERITY_BLOCKING
    assert blocked.lines[0].posted_inventory_quantity_kg == Decimal("10300.000000000000")
    assert blocked.lines[0].commercial_payable_quantity_kg == Decimal("10300.000000000000")


def test_po_line_without_tolerance_blocks_any_excess() -> None:
    line = _line(quantity="10000")
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=supplier,
        physical="10001",
        adjusted="10001",
        snapshot=_snapshot(physical="10001", adjusted="10001", deduction="0"),
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    over = [d for d in result.discrepancies if d.discrepancy_type == DISCREPANCY_OVER_RECEIPT]
    assert len(over) == 1
    assert over[0].severity == SEVERITY_BLOCKING
    assert over[0].difference == "1.000000000000"


def test_contract_price_mismatch_is_blocking_discrepancy() -> None:
    contract_line = _line(
        line_type=LINE_SOURCE_CONTRACT,
        product_id=None,
        price="100",
        contract_line_id=None,
    )
    contract_line = LineTerms(
        **{
            **contract_line.__dict__,
            "line_id": uuid7(),
            "contract_line_id": None,
            "purchase_order_line_id": None,
            "product_id": uuid7(),
        }
    )
    po_line = _line(price="105", product_id=contract_line.product_id)
    contract_map = {po_line.line_id: contract_line}
    supplier = uuid7()
    receipt = _receipt(po_line, supplier_id=supplier)
    result = _calc(
        [po_line],
        [receipt],
        supplier_party_id=supplier,
        contract_lines_for_po=contract_map,
    )
    mismatch = [
        d for d in result.discrepancies if d.discrepancy_type == DISCREPANCY_CONTRACT_PRICE_MISMATCH
    ]
    assert len(mismatch) == 1
    assert mismatch[0].severity == SEVERITY_BLOCKING
    assert mismatch[0].difference == "5"


def test_quality_and_receipt_evidence_mismatches_are_visible_and_blocking() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=supplier,
        adjusted="9600",
        snapshot=_snapshot(adjusted="9700"),
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    mismatches = [
        d
        for d in result.discrepancies
        if d.discrepancy_type == DISCREPANCY_QUALITY_RECEIPT_MISMATCH
    ]
    assert mismatches
    assert any(d.severity == SEVERITY_BLOCKING for d in mismatches)


def test_rejected_outcome_cannot_generate_payable_amount() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=supplier,
        snapshot=_snapshot(outcome="rejected"),
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    row = result.lines[0]
    assert row.accepted_physical_quantity_kg == Decimal("0.000000000000")
    assert row.commercial_payable_quantity_kg == Decimal("0.000000000000")
    assert row.posted_inventory_quantity_kg == Decimal("10000.000000000000")
    assert row.proposed_payable_amount == Decimal("0.00")
    mismatch = [
        d
        for d in result.discrepancies
        if d.discrepancy_type == DISCREPANCY_QUALITY_RECEIPT_MISMATCH
    ]
    assert any(d.severity == SEVERITY_BLOCKING for d in mismatch)


def test_later_source_invalidity_is_blocking_without_rewriting_history() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier, valid=False)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    invalid = [
        d for d in result.discrepancies if d.discrepancy_type == DISCREPANCY_SOURCE_EVIDENCE_INVALID
    ]
    assert len(invalid) == 1
    assert invalid[0].severity == SEVERITY_BLOCKING
    assert result.lines[0].posted_inventory_quantity_kg == Decimal("10000.000000000000")


def test_reversed_receipt_is_excluded_and_recorded_as_information() -> None:
    line = _line()
    supplier = uuid7()
    reversed_receipt = _receipt(line, supplier_id=supplier, status="reversed")
    receipt = _receipt(line, supplier_id=supplier)
    result = _calc([line], [reversed_receipt, receipt], supplier_party_id=supplier)
    row = result.lines[0]
    assert row.posted_inventory_quantity_kg == Decimal("10000.000000000000")
    assert row.reversed_quantity_kg == Decimal("10000.000000000000")
    assert row.commercial_payable_quantity_kg == Decimal("9700.000000000000")
    info = [
        d
        for d in result.discrepancies
        if d.discrepancy_type == DISCREPANCY_REVERSED_RECEIPT_EXCLUDED
    ]
    assert len(info) == 1
    assert info[0].severity == SEVERITY_INFO


def test_missing_deduction_components_with_nonzero_deduction_are_blocking() -> None:
    line = _line()
    supplier = uuid7()
    snapshot = {
        "outcome": "accepted",
        "evaluation_id": str(uuid7()),
        "physical_net_load": "10000",
        "quality_adjusted_quantity": "9700",
        "total_deduction": "300",
        "deduction_lines": [],
    }
    receipt = _receipt(line, supplier_id=supplier, snapshot=snapshot)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    mismatches = [
        item
        for item in result.discrepancies
        if item.discrepancy_type == DISCREPANCY_QUALITY_RECEIPT_MISMATCH
    ]
    assert mismatches
    assert all(item.severity == SEVERITY_BLOCKING for item in mismatches)
    assert any("deduction lines" in item.description for item in mismatches)
    assert not result.adjustments


def test_duplicate_deduction_snapshot_is_blocking_and_not_applied_twice() -> None:
    line = _line()
    supplier = uuid7()
    snapshot = _snapshot(duplicate_rule=True)
    receipt = _receipt(line, supplier_id=supplier, snapshot=snapshot)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    duplicates = [
        d for d in result.discrepancies if d.discrepancy_type == DISCREPANCY_DUPLICATE_DEDUCTION
    ]
    assert len(duplicates) == 1
    assert duplicates[0].severity == SEVERITY_BLOCKING
    # Duplicate evidence is flagged, never applied or persisted twice.
    assert len(result.adjustments) == 1
    assert result.adjustments[0].rule_key == "policy:moisture"
    assert result.adjustments[0].deduction_quantity == Decimal("300")
    # Commercial quantity came from the pinned quality-adjusted value, not re-deducted.
    assert result.lines[0].commercial_payable_quantity_kg == Decimal("9700.000000000000")
    assert result.lines[0].proposed_payable_amount == Decimal("970000.00")


def test_malformed_deduction_snapshot_fields_are_blocking_not_db_errors() -> None:
    line = _line()
    supplier = uuid7()
    snapshot = _snapshot()
    malformed = dict(snapshot["deduction_lines"][0])
    malformed.update(
        {
            "rule_key": "x" * 129,
            "policy_id": "not-a-uuid",
            "policy_version": "not-an-int",
            "sequence_no": 0,
            "affects": "inventory",
        }
    )
    snapshot["deduction_lines"] = [malformed]
    receipt = _receipt(line, supplier_id=supplier, snapshot=snapshot)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    mismatches = [
        item
        for item in result.discrepancies
        if item.discrepancy_type == DISCREPANCY_QUALITY_RECEIPT_MISMATCH
    ]
    assert mismatches
    assert all(item.severity == SEVERITY_BLOCKING for item in mismatches)
    assert not result.adjustments


def test_supplier_product_inventory_and_unit_mismatches_are_blocking() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=uuid7(),
        product_id=uuid7(),
        inventory="9999",
        unit_code="MAUND",
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    types = {d.discrepancy_type for d in result.discrepancies}
    assert "supplier_mismatch" in types
    assert "product_mismatch" in types
    assert "receipt_inventory_mismatch" in types
    assert DISCREPANCY_UNIT_CONVERSION_INVALID in types
    assert all(
        d.severity == SEVERITY_BLOCKING
        for d in result.discrepancies
        if d.discrepancy_type
        in {
            "supplier_mismatch",
            "product_mismatch",
            "receipt_inventory_mismatch",
            DISCREPANCY_UNIT_CONVERSION_INVALID,
        }
    )


def test_invalid_line_pricing_and_dimension_fail_closed() -> None:
    with pytest.raises(ReconciliationPricingInvalidError):
        _line(dimension="count").validate()
    with pytest.raises(ReconciliationPricingInvalidError):
        _line(price="0").validate()


def test_lowercase_currency_raises_pricing_error() -> None:
    with pytest.raises(ReconciliationPricingInvalidError):
        _calc([_line(currency="pkr")], [], supplier_party_id=uuid7(), currency="PKR")


def test_discrepancy_codes_and_qualities_are_stable() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier, valid=True)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    assert all(
        item.severity in {SEVERITY_INFO, SEVERITY_WARNING, SEVERITY_BLOCKING}
        for item in result.discrepancies
    )
    assert len({item.discrepancy_key for item in result.discrepancies}) == len(result.discrepancies)


def test_reconciliation_and_settlement_lifecycle_rules() -> None:
    reconcile_transition(RECONCILIATION_STATUS_DRAFT, RECONCILIATION_STATUS_CALCULATED)
    reconcile_transition(RECONCILIATION_STATUS_CALCULATED, RECONCILIATION_STATUS_APPROVED)
    reconcile_transition(RECONCILIATION_STATUS_APPROVED, RECONCILIATION_STATUS_SUPERSEDED)
    with pytest.raises(InvalidTransitionError):
        reconcile_transition(RECONCILIATION_STATUS_APPROVED, RECONCILIATION_STATUS_CALCULATED)
    with pytest.raises(InvalidTransitionError):
        reconcile_transition(RECONCILIATION_STATUS_CANCELLED, RECONCILIATION_STATUS_CALCULATED)
    settlement_transition(SETTLEMENT_STATUS_PREPARED, SETTLEMENT_STATUS_CANCELLED)
    with pytest.raises(InvalidTransitionError):
        settlement_transition(SETTLEMENT_STATUS_CANCELLED, SETTLEMENT_STATUS_PREPARED)


def test_upstream_correction_discrepancy_classification() -> None:
    for discrepancy_type in (
        DISCREPANCY_SOURCE_EVIDENCE_INVALID,
        DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
        DISCREPANCY_DUPLICATE_DEDUCTION,
        "contract_price_mismatch",
        "receipt_inventory_mismatch",
        "missing_source_evidence",
        "calculation_inconsistency",
        "receipt_line_mismatch",
        "supplier_mismatch",
        "product_mismatch",
        "unit_conversion_invalid",
    ):
        assert requires_upstream_correction(discrepancy_type) is True
    assert UPSTREAM_CORRECTION_REQUIRED_TYPES
    assert requires_upstream_correction(DISCREPANCY_OVER_RECEIPT) is False
    assert requires_upstream_correction(DISCREPANCY_UNDER_RECEIPT) is False
    assert requires_upstream_correction(DISCREPANCY_OVER_RECEIPT_WITHIN_TOLERANCE) is False
    assert requires_upstream_correction(DISCREPANCY_REVERSED_RECEIPT_EXCLUDED) is False


def test_discrepancy_values_carry_typed_kind_and_canonical_numeric_format() -> None:
    line = _line(quantity="15000")
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    result = _calc([line], [receipt], supplier_party_id=supplier)
    assert result.discrepancies
    for discrepancy in result.discrepancies:
        assert discrepancy.value_kind in {"numeric", "text"}
        if discrepancy.value_kind == "numeric":
            assert discrepancy.value_unit is not None
            for value in (
                discrepancy.expected_value,
                discrepancy.actual_value,
                discrepancy.difference,
            ):
                if value is not None:
                    assert re.match(r"^-?[0-9]+(?:\.[0-9]+)?$", value)
    mismatch = _calc(
        [line],
        [_receipt(line, supplier_id=uuid7())],
        supplier_party_id=supplier,
    )
    assert any(
        item.discrepancy_type == "supplier_mismatch" and item.value_kind == "text"
        for item in mismatch.discrepancies
    )


def test_missing_source_evidence_is_blocking() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    broken = replace(
        receipt,
        ticket_physical_quantity=None,
        evaluation_physical_net_load=None,
    )
    result = _calc([line], [broken], supplier_party_id=supplier)
    missing = [
        item for item in result.discrepancies if item.discrepancy_type == "missing_source_evidence"
    ]
    assert len(missing) == 1
    assert missing[0].severity == SEVERITY_BLOCKING
    assert missing[0].value_kind == "text"


def test_calculation_inconsistency_is_blocking() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(
        line,
        supplier_id=supplier,
        adjusted="12000",
        snapshot=_snapshot(physical="10000", adjusted="12000", deduction="-2000"),
    )
    result = _calc([line], [receipt], supplier_party_id=supplier)
    inconsistency = [
        item
        for item in result.discrepancies
        if item.discrepancy_type == "calculation_inconsistency"
    ]
    assert inconsistency
    assert all(item.severity == SEVERITY_BLOCKING for item in inconsistency)


def test_unmatched_receipt_line_is_blocking() -> None:
    line = _line()
    supplier = uuid7()
    receipt = _receipt(line, supplier_id=supplier)
    other_line = replace(receipt, purchase_order_line_id=uuid7())
    result = _calc([line], [other_line], supplier_party_id=supplier)
    mismatched = [
        item for item in result.discrepancies if item.discrepancy_type == "receipt_line_mismatch"
    ]
    assert len(mismatched) == 1
    assert mismatched[0].severity == SEVERITY_BLOCKING
    assert result.proposed_payable_amount == Decimal("0.00")
    # The unmatched posted receipt remains visible as pinned evidence; its
    # snapshot row satisfies the DB discrepancy/receipt consistency guard.
    assert len(result.receipts) == 1
    assert result.receipts[0].receipt_id == other_line.receipt_id
    assert result.receipts[0].source_snapshot["receipt_line_mismatch"] is True
