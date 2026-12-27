"""Pure P3.5 procurement reconciliation and settlement preparation rules.

No ORM, no HTTP, no infrastructure. The engine is deterministic: identical
source evidence and rules produce identical quantities, amounts, discrepancies,
and fingerprints.

Quantity distinctions are intentionally separate (never one ambiguous
"quantity"):
- contracted/allowed quantity from P3.1 commitments (canonical KG)
- weighed quantity from P3.2 tickets
- inspected/accepted physical quantity and quality-adjusted commercial payable
  quantity from the P3.3 decision pinned on the P3.4 receipt
- posted inventory quantity from the P3.4 receipt (physical, never rewritten by
  a commercial quality deduction)

Pricing reuses the P3.1 line model: payable amount is computed from canonical
KG using the snapshotted price-basis quantity/factor and unit price, Decimal
context 28, with one final ROUND_HALF_EVEN money quantization to scale 2.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final, cast

from pyrb.modules.procurement.domain.errors import (
    InvalidTransitionError,
    ReconciliationCalculationInvalidError,
    ReconciliationPricingInvalidError,
)
from pyrb.modules.procurement.domain.receipt_rules import allowed_commitment_kg

# --- Lifecycles -------------------------------------------------------------

RECONCILIATION_STATUS_DRAFT: Final = "draft"
RECONCILIATION_STATUS_CALCULATED: Final = "calculated"
RECONCILIATION_STATUS_APPROVED: Final = "approved"
RECONCILIATION_STATUS_CANCELLED: Final = "cancelled"
RECONCILIATION_STATUS_SUPERSEDED: Final = "superseded"
RECONCILIATION_STATUSES: Final = frozenset(
    {
        RECONCILIATION_STATUS_DRAFT,
        RECONCILIATION_STATUS_CALCULATED,
        RECONCILIATION_STATUS_APPROVED,
        RECONCILIATION_STATUS_CANCELLED,
        RECONCILIATION_STATUS_SUPERSEDED,
    }
)
RECONCILIATION_EDITABLE_STATUSES: Final = frozenset(
    {RECONCILIATION_STATUS_DRAFT, RECONCILIATION_STATUS_CALCULATED}
)
RECONCILIATION_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    RECONCILIATION_STATUS_DRAFT: frozenset(
        {RECONCILIATION_STATUS_CALCULATED, RECONCILIATION_STATUS_CANCELLED}
    ),
    RECONCILIATION_STATUS_CALCULATED: frozenset(
        {
            RECONCILIATION_STATUS_CALCULATED,
            RECONCILIATION_STATUS_APPROVED,
            RECONCILIATION_STATUS_CANCELLED,
        }
    ),
    RECONCILIATION_STATUS_APPROVED: frozenset({RECONCILIATION_STATUS_SUPERSEDED}),
    RECONCILIATION_STATUS_CANCELLED: frozenset(),
    RECONCILIATION_STATUS_SUPERSEDED: frozenset(),
}

SCOPE_PURCHASE_ORDER: Final = "purchase_order"
SCOPE_CONTRACT: Final = "contract"
SCOPES: Final = frozenset({SCOPE_PURCHASE_ORDER, SCOPE_CONTRACT})

LINE_SOURCE_PURCHASE_ORDER: Final = "purchase_order_line"
LINE_SOURCE_CONTRACT: Final = "contract_line"
LINE_SOURCE_TYPES: Final = frozenset({LINE_SOURCE_PURCHASE_ORDER, LINE_SOURCE_CONTRACT})

SETTLEMENT_STATUS_PREPARED: Final = "prepared"
SETTLEMENT_STATUS_CANCELLED: Final = "cancelled"
SETTLEMENT_STATUSES: Final = frozenset({SETTLEMENT_STATUS_PREPARED, SETTLEMENT_STATUS_CANCELLED})
SETTLEMENT_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    SETTLEMENT_STATUS_PREPARED: frozenset({SETTLEMENT_STATUS_CANCELLED}),
    SETTLEMENT_STATUS_CANCELLED: frozenset(),
}

SEVERITY_INFO: Final = "info"
SEVERITY_WARNING: Final = "warning"
SEVERITY_BLOCKING: Final = "blocking"
SEVERITY_LEVELS: Final = frozenset({SEVERITY_INFO, SEVERITY_WARNING, SEVERITY_BLOCKING})

DISCREPANCY_STATUS_OPEN: Final = "open"
DISCREPANCY_STATUS_RESOLVED: Final = "resolved"
DISCREPANCY_STATUS_SUPERSEDED: Final = "superseded"
DISCREPANCY_STATUSES: Final = frozenset(
    {
        DISCREPANCY_STATUS_OPEN,
        DISCREPANCY_STATUS_RESOLVED,
        DISCREPANCY_STATUS_SUPERSEDED,
    }
)

# Discrepancy types supported by actual source data.
DISCREPANCY_UNDER_RECEIPT: Final = "under_receipt"
DISCREPANCY_OVER_RECEIPT: Final = "over_receipt"
DISCREPANCY_OVER_RECEIPT_WITHIN_TOLERANCE: Final = "over_receipt_within_tolerance"
DISCREPANCY_CONTRACT_PRICE_MISMATCH: Final = "contract_price_mismatch"
DISCREPANCY_QUALITY_RECEIPT_MISMATCH: Final = "quality_receipt_mismatch"
DISCREPANCY_SOURCE_EVIDENCE_INVALID: Final = "source_evidence_invalid"
DISCREPANCY_SUPPLIER_MISMATCH: Final = "supplier_mismatch"
DISCREPANCY_PRODUCT_MISMATCH: Final = "product_mismatch"
DISCREPANCY_RECEIPT_INVENTORY_MISMATCH: Final = "receipt_inventory_mismatch"
DISCREPANCY_UNIT_CONVERSION_INVALID: Final = "unit_conversion_invalid"
DISCREPANCY_MISSING_SOURCE_EVIDENCE: Final = "missing_source_evidence"
DISCREPANCY_REVERSED_RECEIPT_EXCLUDED: Final = "reversed_receipt_excluded"
DISCREPANCY_DUPLICATE_DEDUCTION: Final = "duplicate_deduction"
DISCREPANCY_CALCULATION_INCONSISTENCY: Final = "calculation_inconsistency"
DISCREPANCY_RECEIPT_LINE_MISMATCH: Final = "receipt_line_mismatch"

# Resolving these discrepancies as commercial exceptions would leave invalid
# upstream evidence authoritative; they must be corrected in the owning module
# and the reconciliation recalculated.
UPSTREAM_CORRECTION_REQUIRED_TYPES: Final = frozenset(
    {
        DISCREPANCY_SOURCE_EVIDENCE_INVALID,
        DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
        DISCREPANCY_RECEIPT_INVENTORY_MISMATCH,
        DISCREPANCY_MISSING_SOURCE_EVIDENCE,
        DISCREPANCY_DUPLICATE_DEDUCTION,
        DISCREPANCY_CALCULATION_INCONSISTENCY,
        DISCREPANCY_RECEIPT_LINE_MISMATCH,
        DISCREPANCY_SUPPLIER_MISMATCH,
        DISCREPANCY_PRODUCT_MISMATCH,
        DISCREPANCY_UNIT_CONVERSION_INVALID,
        DISCREPANCY_CONTRACT_PRICE_MISMATCH,
    }
)


def requires_upstream_correction(discrepancy_type: str) -> bool:
    return discrepancy_type in UPSTREAM_CORRECTION_REQUIRED_TYPES


CALCULATION_PRECISION: Final = 28
CALCULATION_VERSION: Final = "p3.5-v1"
MONEY_SCALE: Final = 2
_MONEY_QUANTUM: Final = Decimal("0.01")
_MAX_MONEY: Final = Decimal("10000000000000000")
_KG_QUANTUM: Final = Decimal("0.000000000001")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_NUMERIC_VALUE_RE = re.compile(r"^-?[0-9]+(?:\.[0-9]+)?$")
_ELIGIBLE_OUTCOMES: Final = frozenset({"accepted", "conditionally_accepted"})


def reconcile_transition(current: str, target: str) -> None:
    if target == current and target == RECONCILIATION_STATUS_DRAFT:
        return
    if target not in RECONCILIATION_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(
            f"Reconciliation transition from {current!r} to {target!r} is not permitted."
        )


def settlement_transition(current: str, target: str) -> None:
    if target not in SETTLEMENT_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(
            f"Settlement preparation transition from {current!r} to {target!r} is not permitted."
        )


def normalize_currency(value: Any) -> str:
    if not isinstance(value, str):
        raise ReconciliationPricingInvalidError("Currency must be a three-letter ISO code.")
    cleaned = value.strip().upper()
    if not _CURRENCY_RE.match(cleaned):
        raise ReconciliationPricingInvalidError("Currency must be a three-letter ISO code.")
    return cleaned


def _decimal(value: Any, *, field: str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise ReconciliationPricingInvalidError(f"{field} must be a decimal string or integer.")
    try:
        parsed = Decimal(value) if not isinstance(value, str) else Decimal(value.strip())
    except InvalidOperation as exc:
        raise ReconciliationPricingInvalidError(f"{field} is not a valid decimal.") from exc
    if not parsed.is_finite():
        raise ReconciliationPricingInvalidError(f"{field} must be finite.")
    return parsed


def _positive(value: Any, *, field: str) -> Decimal:
    parsed = _decimal(value, field=field)
    if parsed <= 0:
        raise ReconciliationPricingInvalidError(f"{field} must be strictly positive.")
    return parsed


def _quantize_display_kg(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        return Decimal(value).quantize(_KG_QUANTUM, rounding=ROUND_HALF_EVEN)


def _format_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def compute_payable_amount(
    quantity_kg: Decimal,
    *,
    price_basis_quantity: Decimal,
    price_basis_unit_factor: Decimal,
    unit_price: Decimal,
) -> tuple[Decimal, dict[str, str]]:
    """Compute a monetary amount for a canonical KG quantity at a P3.1 price.

    Canonical KG has factor 1. Intermediate arithmetic uses Decimal context 28;
    final money is quantized once to 2dp ROUND_HALF_EVEN.
    """
    quantity = Decimal(quantity_kg)
    basis_qty = _positive(price_basis_quantity, field="price_basis_quantity")
    basis_factor = _positive(price_basis_unit_factor, field="price_basis_unit_factor")
    price = _positive(unit_price, field="unit_price")
    if quantity < 0:
        raise ReconciliationPricingInvalidError("Payable quantity must not be negative.")
    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        if quantity == 0:
            in_basis = Decimal("0")
            unrounded = Decimal("0")
            amount = Decimal("0.00")
        else:
            in_basis = quantity / basis_factor
            unrounded = in_basis / basis_qty * price
            try:
                amount = unrounded.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
            except InvalidOperation as exc:
                raise ReconciliationPricingInvalidError(
                    "Payable amount exceeds the supported envelope."
                ) from exc
    if amount < 0 or amount >= _MAX_MONEY:
        raise ReconciliationPricingInvalidError("Payable amount exceeds the supported envelope.")
    trace = {
        "payable_quantity_kg": format(quantity, "f"),
        "price_basis_quantity": format(basis_qty, "f"),
        "price_basis_unit_factor": format(basis_factor, "f"),
        "unit_price": format(price, "f"),
        "quantity_in_price_basis": format(in_basis, "f"),
        "unrounded_amount": format(unrounded, "f"),
        "amount": format(amount, "f"),
        "rounding_mode": "half_even",
        "scale": str(MONEY_SCALE),
    }
    return amount, trace


def canonical_fingerprint(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LineTerms:
    line_type: str
    line_id: Any
    line_number: int
    contract_line_id: Any | None
    purchase_order_line_id: Any | None
    product_id: Any
    product_variant_id: Any | None
    contracted_quantity: Decimal
    unit_id: Any
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: Any
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None
    currency: str

    def validate(self) -> None:
        if self.line_type not in LINE_SOURCE_TYPES:
            raise ReconciliationPricingInvalidError("Unsupported reconciliation line type.")
        if self.dimension_code != "mass":
            raise ReconciliationPricingInvalidError(
                "Reconciliation pricing requires mass-dimension procurement lines."
            )
        normalized = normalize_currency(self.currency)
        if normalized != self.currency:
            raise ReconciliationPricingInvalidError("Line currency must be uppercase ISO.")
        _positive(self.contracted_quantity, field="contracted_quantity")
        _positive(self.unit_factor_snapshot, field="unit_factor_snapshot")
        _positive(self.price_basis_quantity, field="price_basis_quantity")
        _positive(self.price_basis_unit_factor_snapshot, field="price_basis_unit_factor_snapshot")
        _positive(self.unit_price, field="unit_price")
        if self.quantity_tolerance_percent is not None:
            tolerance = _decimal(
                self.quantity_tolerance_percent, field="quantity_tolerance_percent"
            )
            if tolerance < 0 or tolerance > 100:
                raise ReconciliationPricingInvalidError(
                    "quantity_tolerance_percent must be between 0 and 100."
                )

    @property
    def contracted_quantity_kg(self) -> Decimal:
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            return Decimal(self.contracted_quantity) * Decimal(self.unit_factor_snapshot)

    @property
    def allowed_quantity_kg(self) -> Decimal:
        if self.line_type == LINE_SOURCE_CONTRACT:
            with localcontext() as ctx:
                ctx.prec = CALCULATION_PRECISION
                tolerance_kg = allowed_commitment_kg(
                    self.contracted_quantity,
                    self.unit_factor_snapshot,
                    tolerance_percent=self.quantity_tolerance_percent,
                )
                return tolerance_kg
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            return Decimal(self.contracted_quantity) * Decimal(self.unit_factor_snapshot)

    def pricing_snapshot(self) -> dict[str, Any]:
        return {
            "line_type": self.line_type,
            "line_id": str(self.line_id),
            "line_number": str(self.line_number),
            "contract_line_id": None
            if self.contract_line_id is None
            else str(self.contract_line_id),
            "purchase_order_line_id": None
            if self.purchase_order_line_id is None
            else str(self.purchase_order_line_id),
            "contracted_quantity": format(Decimal(self.contracted_quantity), "f"),
            "unit_code_snapshot": self.unit_code_snapshot,
            "unit_factor_snapshot": format(Decimal(self.unit_factor_snapshot), "f"),
            "price_basis_quantity": format(Decimal(self.price_basis_quantity), "f"),
            "price_basis_unit_code_snapshot": self.price_basis_unit_code_snapshot,
            "price_basis_unit_factor_snapshot": format(
                Decimal(self.price_basis_unit_factor_snapshot), "f"
            ),
            "dimension_code": self.dimension_code,
            "unit_price": format(Decimal(self.unit_price), "f"),
            "quantity_tolerance_percent": None
            if self.quantity_tolerance_percent is None
            else format(Decimal(self.quantity_tolerance_percent), "f"),
            "currency": self.currency,
        }


@dataclass(frozen=True)
class ReceiptFact:
    receipt_id: Any
    receipt_number: str
    receipt_date: date
    status: str
    supplier_party_id: Any
    product_id: Any
    product_variant_id: Any | None
    contract_id: Any | None
    purchase_order_id: Any | None
    purchase_order_line_id: Any | None
    contract_line_id: Any | None
    unit_code: str
    physical_quantity: Decimal
    inventory_quantity: Decimal
    quality_adjusted_quantity: Decimal
    quality_snapshot: dict[str, Any]
    ticket_physical_quantity: Decimal | None
    ticket_status: str | None
    ticket_voided: bool
    decision_outcome: str | None
    decision_authoritative: bool | None
    evaluation_physical_net_load: Decimal | None
    evaluation_quality_adjusted_quantity: Decimal | None
    source_evidence_valid: bool


@dataclass(frozen=True)
class ReceiptSnapshot:
    receipt_id: Any
    receipt_number: str
    receipt_date: date
    supplier_party_id: Any
    product_id: Any
    product_variant_id: Any | None
    contract_id: Any | None
    purchase_order_id: Any | None
    purchase_order_line_id: Any | None
    contract_line_id: Any | None
    weighed_quantity_kg: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    quality_deduction_quantity_kg: Decimal
    source_evidence_valid: bool
    source_snapshot: dict[str, Any]


@dataclass(frozen=True)
class AdjustmentSnapshot:
    line_id: Any
    receipt_id: Any
    evaluation_id: Any
    sequence_no: int
    rule_key: str
    policy_id: Any
    policy_code: str
    policy_version: int
    policy_type: str
    parameter_id: Any | None
    calculation_basis: str
    basis_quantity: Decimal
    deduction_quantity: Decimal
    explanation: str
    affects: str


@dataclass(frozen=True)
class DiscrepancyDraft:
    discrepancy_key: str
    discrepancy_type: str
    severity: str
    description: str
    line_id: Any | None
    source_receipt_id: Any | None
    expected_value: str | None
    actual_value: str | None
    difference: str | None
    value_unit: str | None
    value_kind: str


@dataclass(frozen=True)
class LineCalculation:
    sequence_no: int
    line_type: str
    line_id: Any
    line_number: int
    contract_line_id: Any | None
    purchase_order_line_id: Any | None
    product_id: Any
    product_variant_id: Any | None
    contracted_quantity: Decimal
    unit_id: Any
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: Any
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None
    currency: str
    contracted_quantity_kg: Decimal
    allowed_quantity_kg: Decimal
    weighed_quantity_kg: Decimal
    inspected_quantity_kg: Decimal
    accepted_physical_quantity_kg: Decimal
    posted_inventory_quantity_kg: Decimal
    commercial_payable_quantity_kg: Decimal
    quality_deduction_quantity_kg: Decimal
    remaining_contractual_quantity_kg: Decimal
    outstanding_quantity_kg: Decimal
    over_received_quantity_kg: Decimal
    reversed_quantity_kg: Decimal
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    pricing_snapshot: dict[str, Any]
    adjustment_snapshot: list[dict[str, Any]]


@dataclass(frozen=True)
class ReconciliationCalculation:
    lines: tuple[LineCalculation, ...]
    receipts: tuple[ReceiptSnapshot, ...]
    adjustments: tuple[AdjustmentSnapshot, ...]
    discrepancies: tuple[DiscrepancyDraft, ...]
    gross_commercial_amount: Decimal
    approved_adjustment_amount: Decimal
    proposed_payable_amount: Decimal
    source_fingerprint: str
    source_snapshot: dict[str, Any]


def _safe_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, (bool, float)):
        return None
    try:
        parsed = Decimal(value) if not isinstance(value, str) else Decimal(value.strip())
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def _valid_uuid_value(value: Any) -> bool:
    if value is None or isinstance(value, (bool, float)):
        return False
    try:
        uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError):
        return False
    return True


def _parse_adjustments(
    receipt: ReceiptFact,
    line_id: Any,
) -> tuple[list[AdjustmentSnapshot], list[DiscrepancyDraft], list[str]]:
    snapshot = receipt.quality_snapshot
    parse_discrepancies: list[DiscrepancyDraft] = []
    keys: list[str] = []
    lines = snapshot.get("deduction_lines") if isinstance(snapshot, dict) else None
    if not isinstance(lines, list):
        parse_discrepancies.append(
            _discrepancy(
                key=f"quality_snapshot_invalid:{receipt.receipt_id}",
                discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                severity=SEVERITY_BLOCKING,
                description="Posted receipt quality snapshot has no deduction line list.",
                line_id=line_id,
                receipt_id=receipt.receipt_id,
                unit="KG",
            )
        )
        return [], parse_discrepancies, keys
    adjustments: list[AdjustmentSnapshot] = []
    applied_rule_keys: set[str] = set()
    for item in lines:
        if not isinstance(item, dict):
            parse_discrepancies.append(
                _discrepancy(
                    key=f"quality_snapshot_invalid:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Posted receipt quality deduction line is malformed.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    unit="KG",
                )
            )
            continue
        rule_key = str(item.get("rule_key") or "")
        if not rule_key:
            parse_discrepancies.append(
                _discrepancy(
                    key=f"quality_snapshot_invalid:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Posted receipt quality deduction line has no rule key.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    unit="KG",
                )
            )
            continue
        keys.append(rule_key)
        basis = _safe_decimal(item.get("basis_quantity"))
        deduction = _safe_decimal(item.get("deduction_amount"))
        raw_version = item.get("policy_version")
        raw_sequence = item.get("sequence_no")
        try:
            if isinstance(raw_version, bool) or isinstance(raw_sequence, bool):
                raise ValueError
            policy_version = int(raw_version) if raw_version is not None else 0
            sequence_no = int(raw_sequence) if raw_sequence is not None else len(adjustments) + 1
        except (TypeError, ValueError):
            policy_version = 0
            sequence_no = 0
        policy_code = "" if item.get("policy_code") is None else str(item.get("policy_code"))
        policy_type = "" if item.get("policy_type") is None else str(item.get("policy_type"))
        calculation_basis = (
            "" if item.get("calculation_basis") is None else str(item.get("calculation_basis"))
        )
        affects = "" if item.get("affects") is None else str(item.get("affects"))
        invalid = (
            basis is None
            or deduction is None
            or basis < 0
            or deduction < 0
            or policy_version < 1
            or sequence_no < 1
            or not _valid_uuid_value(item.get("policy_id"))
            or (
                item.get("parameter_id") is not None
                and not _valid_uuid_value(item.get("parameter_id"))
            )
            or not policy_code
            or len(policy_code) > 40
            or not policy_type
            or len(policy_type) > 40
            or not calculation_basis
            or len(calculation_basis) > 32
            or affects not in ("commercial_quantity", "both")
            or len(rule_key) > 128
        )
        if invalid:
            parse_discrepancies.append(
                _discrepancy(
                    key=f"quality_snapshot_invalid:{receipt.receipt_id}:{rule_key}",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Posted receipt quality deduction line is incomplete.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    unit="KG",
                )
            )
            continue
        if rule_key in applied_rule_keys:
            continue
        applied_rule_keys.add(rule_key)
        adjustments.append(
            AdjustmentSnapshot(
                line_id=line_id,
                receipt_id=receipt.receipt_id,
                evaluation_id=snapshot.get("evaluation_id"),
                sequence_no=sequence_no,
                rule_key=rule_key,
                policy_id=item.get("policy_id"),
                policy_code=policy_code,
                policy_version=policy_version,
                policy_type=policy_type,
                parameter_id=item.get("parameter_id"),
                calculation_basis=calculation_basis,
                basis_quantity=cast(Decimal, basis),
                deduction_quantity=cast(Decimal, deduction),
                explanation=str(item.get("explanation") or ""),
                affects=affects,
            )
        )
    return adjustments, parse_discrepancies, keys


def _discrepancy(
    *,
    key: str,
    discrepancy_type: str,
    severity: str,
    description: str,
    line_id: Any | None,
    receipt_id: Any | None,
    expected: Any = None,
    actual: Any = None,
    difference: Any = None,
    unit: str | None = None,
) -> DiscrepancyDraft:
    expected_text = None if expected is None else str(expected)
    actual_text = None if actual is None else str(actual)
    difference_text = None if difference is None else str(difference)
    provided = [
        value for value in (expected_text, actual_text, difference_text) if value is not None
    ]
    value_kind = (
        "numeric"
        if provided and all(_NUMERIC_VALUE_RE.match(value) for value in provided)
        else "text"
    )
    return DiscrepancyDraft(
        discrepancy_key=key,
        discrepancy_type=discrepancy_type,
        severity=severity,
        description=description,
        line_id=line_id,
        source_receipt_id=receipt_id,
        expected_value=expected_text,
        actual_value=actual_text,
        difference=difference_text,
        value_unit=unit,
        value_kind=value_kind,
    )


def _price_mismatch(
    line: LineTerms,
    contract_terms: LineTerms,
) -> bool:
    return (
        Decimal(line.unit_price) != Decimal(contract_terms.unit_price)
        or Decimal(line.price_basis_quantity) != Decimal(contract_terms.price_basis_quantity)
        or Decimal(line.price_basis_unit_factor_snapshot)
        != Decimal(contract_terms.price_basis_unit_factor_snapshot)
        or line.dimension_code != contract_terms.dimension_code
        or line.price_basis_unit_code_snapshot != contract_terms.price_basis_unit_code_snapshot
    )


def calculate_reconciliation(
    *,
    lines: list[LineTerms],
    receipts: list[ReceiptFact],
    supplier_party_id: Any,
    currency: str,
    contract_lines_for_po: dict[Any, LineTerms] | None = None,
    source_meta: dict[str, Any] | None = None,
) -> ReconciliationCalculation:
    """Deterministically reconcile commitment lines against posted receipts."""
    if not lines:
        raise ReconciliationCalculationInvalidError("Reconciliation requires at least one line.")
    normalized_currency = normalize_currency(currency)
    contract_map = contract_lines_for_po or {}
    for terms in lines:
        terms.validate()
        if terms.currency != normalized_currency:
            raise ReconciliationPricingInvalidError(
                "All reconciliation lines must share the target currency."
            )
    ordered_lines = sorted(lines, key=lambda item: (item.line_number, str(item.line_id)))
    line_by_id = {terms.line_id: terms for terms in ordered_lines}

    discrepancies: list[DiscrepancyDraft] = []
    receipt_snapshots: list[ReceiptSnapshot] = []
    adjustments: list[AdjustmentSnapshot] = []
    line_receipts: dict[Any, list[ReceiptFact]] = {terms.line_id: [] for terms in ordered_lines}
    reversed_by_line: dict[Any, Decimal] = {terms.line_id: Decimal("0") for terms in ordered_lines}

    sorted_receipts = sorted(
        receipts,
        key=lambda item: (item.receipt_date, item.receipt_number, str(item.receipt_id)),
    )
    for receipt in sorted_receipts:
        if receipt.status == "reversed":
            line_id = (
                receipt.purchase_order_line_id
                if receipt.purchase_order_line_id is not None
                else receipt.contract_line_id
            )
            if line_id in reversed_by_line:
                reversed_by_line[line_id] += Decimal(receipt.physical_quantity)
            continue
        if receipt.status != "posted":
            continue
        line_id = (
            receipt.purchase_order_line_id
            if receipt.purchase_order_line_id is not None
            else receipt.contract_line_id
        )
        if line_id not in line_by_id:
            discrepancies.append(
                _discrepancy(
                    key=f"receipt_line_mismatch:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_RECEIPT_LINE_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Posted receipt is not linked to a line in this reconciliation scope."
                    ),
                    line_id=None,
                    receipt_id=receipt.receipt_id,
                    expected="reconciliation_scope_line",
                    actual=str(line_id),
                )
            )
            physical = Decimal(receipt.physical_quantity)
            inventory = Decimal(receipt.inventory_quantity)
            adjusted = Decimal(receipt.quality_adjusted_quantity)
            snapshot = dict(receipt.quality_snapshot or {})
            accepted_outcome = snapshot.get("outcome") in _ELIGIBLE_OUTCOMES
            accepted_physical = physical if accepted_outcome and physical > 0 else Decimal("0")
            commercial = (
                adjusted
                if accepted_outcome and Decimal("0") <= adjusted <= accepted_physical
                else Decimal("0")
            )
            safe_inventory = inventory if inventory >= 0 else Decimal("0")
            weighed = (
                Decimal(receipt.ticket_physical_quantity)
                if receipt.ticket_physical_quantity is not None
                else Decimal("0")
            )
            if weighed < 0:
                weighed = Decimal("0")
            deduction = (
                physical - adjusted
                if accepted_outcome and Decimal("0") <= adjusted <= physical
                else Decimal("0")
            )
            receipt_snapshots.append(
                ReceiptSnapshot(
                    receipt_id=receipt.receipt_id,
                    receipt_number=receipt.receipt_number,
                    receipt_date=receipt.receipt_date,
                    supplier_party_id=receipt.supplier_party_id,
                    product_id=receipt.product_id,
                    product_variant_id=receipt.product_variant_id,
                    contract_id=receipt.contract_id,
                    purchase_order_id=receipt.purchase_order_id,
                    purchase_order_line_id=receipt.purchase_order_line_id,
                    contract_line_id=receipt.contract_line_id,
                    weighed_quantity_kg=_quantize_display_kg(weighed),
                    accepted_physical_quantity_kg=_quantize_display_kg(accepted_physical),
                    posted_inventory_quantity_kg=_quantize_display_kg(safe_inventory),
                    commercial_payable_quantity_kg=_quantize_display_kg(commercial),
                    quality_deduction_quantity_kg=_quantize_display_kg(deduction),
                    source_evidence_valid=receipt.source_evidence_valid,
                    source_snapshot={
                        "receipt_line_mismatch": True,
                        "quality_snapshot": snapshot,
                        "physical_quantity": _format_decimal(physical),
                        "inventory_quantity": _format_decimal(inventory),
                        "quality_adjusted_quantity": _format_decimal(adjusted),
                    },
                )
            )
            continue
        terms = line_by_id[line_id]
        line_receipts[line_id].append(receipt)

        physical = Decimal(receipt.physical_quantity)
        inventory = Decimal(receipt.inventory_quantity)
        adjusted = Decimal(receipt.quality_adjusted_quantity)
        snapshot = dict(receipt.quality_snapshot or {})

        # Supplier / product / unit contract with the reconciliation scope.
        if receipt.supplier_party_id != supplier_party_id:
            discrepancies.append(
                _discrepancy(
                    key=f"supplier_mismatch:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_SUPPLIER_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Receipt supplier differs from the reconciliation supplier.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=str(supplier_party_id),
                    actual=str(receipt.supplier_party_id),
                )
            )
        product_ok = receipt.product_id == terms.product_id and (
            terms.product_variant_id is None
            or receipt.product_variant_id is None
            or receipt.product_variant_id == terms.product_variant_id
        )
        if not product_ok:
            discrepancies.append(
                _discrepancy(
                    key=f"product_mismatch:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_PRODUCT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Receipt product or variant differs from the commitment line.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=str(terms.product_id),
                    actual=str(receipt.product_id),
                )
            )
        if receipt.unit_code != "KG":
            discrepancies.append(
                _discrepancy(
                    key=f"unit_conversion_invalid:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_UNIT_CONVERSION_INVALID,
                    severity=SEVERITY_BLOCKING,
                    description="Posted receipt quantity is not canonical KG.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="KG",
                    actual=receipt.unit_code,
                )
            )
        if physical <= 0 or inventory <= 0 or adjusted < 0 or adjusted > physical:
            discrepancies.append(
                _discrepancy(
                    key=f"calculation_inconsistency:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_CALCULATION_INCONSISTENCY,
                    severity=SEVERITY_BLOCKING,
                    description="Posted receipt quantities violate quantity invariants.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="0 <= commercial <= physical and physical > 0",
                    actual=f"physical={physical} inventory={inventory} adjusted={adjusted}",
                    unit="KG",
                )
            )
        if inventory != physical:
            discrepancies.append(
                _discrepancy(
                    key=f"receipt_inventory_mismatch:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_RECEIPT_INVENTORY_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Posted inventory quantity differs from the physical receipt quantity."
                    ),
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=_format_decimal(physical),
                    actual=_format_decimal(inventory),
                    difference=_format_decimal(inventory - physical),
                    unit="KG",
                )
            )

        # Source evidence / P3.3 quality snapshot consistency.
        snapshot_outcome = snapshot.get("outcome")
        snapshot_physical = _safe_decimal(snapshot.get("physical_net_load"))
        snapshot_adjusted = _safe_decimal(snapshot.get("quality_adjusted_quantity"))
        snapshot_deduction = _safe_decimal(snapshot.get("total_deduction"))
        accepted_outcome = snapshot_outcome in _ELIGIBLE_OUTCOMES
        if not accepted_outcome:
            discrepancies.append(
                _discrepancy(
                    key=f"quality_receipt_mismatch:{receipt.receipt_id}:outcome",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Receipt quality snapshot outcome is not accepted material.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="accepted or conditionally_accepted",
                    actual=str(snapshot_outcome),
                )
            )
        if receipt.decision_outcome is not None and receipt.decision_outcome != snapshot_outcome:
            discrepancies.append(
                _discrepancy(
                    key=f"quality_receipt_mismatch:{receipt.receipt_id}:decision",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Current quality decision outcome differs from receipt snapshot.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=str(snapshot_outcome),
                    actual=str(receipt.decision_outcome),
                )
            )
        if not receipt.source_evidence_valid:
            discrepancies.append(
                _discrepancy(
                    key=f"source_evidence_invalid:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_SOURCE_EVIDENCE_INVALID,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Receipt ticket or quality decision evidence is no longer authoritative."
                    ),
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="finalized ticket + authoritative decision",
                    actual=(
                        f"ticket_status={receipt.ticket_status} "
                        f"decision_authoritative={receipt.decision_authoritative} "
                        f"voided={receipt.ticket_voided}"
                    ),
                )
            )
        if (
            receipt.ticket_physical_quantity is None
            or receipt.evaluation_physical_net_load is None
            or receipt.evaluation_quality_adjusted_quantity is None
            or snapshot_physical is None
            or snapshot_adjusted is None
        ):
            discrepancies.append(
                _discrepancy(
                    key=f"missing_source_evidence:{receipt.receipt_id}",
                    discrepancy_type=DISCREPANCY_MISSING_SOURCE_EVIDENCE,
                    severity=SEVERITY_BLOCKING,
                    description="Required weighbridge or quality source evidence is missing.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="ticket and evaluation evidence",
                    actual="missing",
                )
            )
        else:
            if (
                Decimal(receipt.ticket_physical_quantity) != physical
                or Decimal(receipt.evaluation_physical_net_load) != physical
                or Decimal(receipt.evaluation_quality_adjusted_quantity) != adjusted
            ):
                discrepancies.append(
                    _discrepancy(
                        key=f"quality_receipt_mismatch:{receipt.receipt_id}:quantities",
                        discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                        severity=SEVERITY_BLOCKING,
                        description=(
                            "Receipt quantities differ from weighbridge or quality evaluation "
                            "evidence."
                        ),
                        line_id=line_id,
                        receipt_id=receipt.receipt_id,
                        expected=(
                            f"ticket_physical={receipt.ticket_physical_quantity} "
                            f"evaluation_physical={receipt.evaluation_physical_net_load} "
                            f"evaluation_adjusted="
                            f"{receipt.evaluation_quality_adjusted_quantity}"
                        ),
                        actual=f"physical={physical} adjusted={adjusted}",
                        unit="KG",
                    )
                )
        if (
            snapshot_physical is not None
            and snapshot_adjusted is not None
            and snapshot_outcome in _ELIGIBLE_OUTCOMES
            and (snapshot_physical != physical or snapshot_adjusted != adjusted)
        ):
            discrepancies.append(
                _discrepancy(
                    key=f"quality_receipt_mismatch:{receipt.receipt_id}:snapshot",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description="Receipt quantity differs from its pinned quality snapshot.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=(f"physical={snapshot_physical} adjusted={snapshot_adjusted}"),
                    actual=f"physical={physical} adjusted={adjusted}",
                    unit="KG",
                )
            )
        if snapshot_physical is not None and snapshot_adjusted is not None:
            expected_deduction = snapshot_physical - snapshot_adjusted
            if snapshot_deduction is None or snapshot_deduction != expected_deduction:
                discrepancies.append(
                    _discrepancy(
                        key=f"quality_receipt_mismatch:{receipt.receipt_id}:deduction",
                        discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                        severity=SEVERITY_BLOCKING,
                        description=(
                            "Quality snapshot total deduction does not equal physical minus "
                            "commercial quantity."
                        ),
                        line_id=line_id,
                        receipt_id=receipt.receipt_id,
                        expected=_format_decimal(expected_deduction),
                        actual=_format_decimal(snapshot_deduction),
                        difference=None
                        if snapshot_deduction is None
                        else _format_decimal(snapshot_deduction - expected_deduction),
                        unit="KG",
                    )
                )
        parsed_adjustments, parse_discrepancies, rule_keys = _parse_adjustments(receipt, line_id)
        discrepancies.extend(parse_discrepancies)
        duplicates = {key for key in rule_keys if rule_keys.count(key) > 1}
        for duplicate_key in sorted(duplicates):
            discrepancies.append(
                _discrepancy(
                    key=f"duplicate_deduction:{receipt.receipt_id}:{duplicate_key}",
                    discrepancy_type=DISCREPANCY_DUPLICATE_DEDUCTION,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "The same quality deduction rule appears more than once in the "
                        "receipt snapshot; it is never applied twice."
                    ),
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected="1",
                    actual=str(rule_keys.count(duplicate_key)),
                    unit="occurrences",
                )
            )
        adjustment_sum = sum((item.deduction_quantity for item in parsed_adjustments), Decimal("0"))
        if (
            snapshot_physical is not None
            and snapshot_adjusted is not None
            and adjustment_sum != snapshot_physical - snapshot_adjusted
        ):
            discrepancies.append(
                _discrepancy(
                    key=f"quality_receipt_mismatch:{receipt.receipt_id}:adjustments",
                    discrepancy_type=DISCREPANCY_QUALITY_RECEIPT_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Quality deduction lines do not sum to the approved commercial "
                        "quantity difference."
                    ),
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=_format_decimal(snapshot_physical - snapshot_adjusted),
                    actual=_format_decimal(adjustment_sum),
                    difference=_format_decimal(
                        adjustment_sum - (snapshot_physical - snapshot_adjusted)
                    ),
                    unit="KG",
                )
            )

        accepted_physical = physical if accepted_outcome else Decimal("0")
        commercial = adjusted if accepted_outcome else Decimal("0")
        if accepted_physical < 0 or commercial < 0 or commercial > accepted_physical:
            discrepancies.append(
                _discrepancy(
                    key=f"calculation_inconsistency:{receipt.receipt_id}:payable",
                    discrepancy_type=DISCREPANCY_CALCULATION_INCONSISTENCY,
                    severity=SEVERITY_BLOCKING,
                    description="Commercial payable quantity exceeds accepted physical quantity.",
                    line_id=line_id,
                    receipt_id=receipt.receipt_id,
                    expected=_format_decimal(accepted_physical),
                    actual=_format_decimal(commercial),
                    difference=_format_decimal(commercial - accepted_physical),
                    unit="KG",
                )
            )
            commercial = Decimal("0")
        weighed = (
            Decimal(receipt.ticket_physical_quantity)
            if receipt.ticket_physical_quantity is not None
            else Decimal("0")
        )
        if accepted_outcome and adjusted <= physical:
            quality_deduction = physical - adjusted
        else:
            quality_deduction = Decimal("0")
        if accepted_outcome:
            adjustments.extend(parsed_adjustments)
        receipt_snapshots.append(
            ReceiptSnapshot(
                receipt_id=receipt.receipt_id,
                receipt_number=receipt.receipt_number,
                receipt_date=receipt.receipt_date,
                supplier_party_id=receipt.supplier_party_id,
                product_id=receipt.product_id,
                product_variant_id=receipt.product_variant_id,
                contract_id=receipt.contract_id,
                purchase_order_id=receipt.purchase_order_id,
                purchase_order_line_id=receipt.purchase_order_line_id,
                contract_line_id=receipt.contract_line_id,
                weighed_quantity_kg=_quantize_display_kg(weighed),
                accepted_physical_quantity_kg=_quantize_display_kg(accepted_physical),
                posted_inventory_quantity_kg=_quantize_display_kg(inventory),
                commercial_payable_quantity_kg=_quantize_display_kg(commercial),
                quality_deduction_quantity_kg=_quantize_display_kg(quality_deduction),
                source_evidence_valid=receipt.source_evidence_valid,
                source_snapshot={
                    "quality_snapshot": snapshot,
                    "ticket_physical_quantity": _format_decimal(receipt.ticket_physical_quantity),
                    "ticket_status": receipt.ticket_status,
                    "ticket_voided": receipt.ticket_voided,
                    "decision_outcome": receipt.decision_outcome,
                    "decision_authoritative": receipt.decision_authoritative,
                    "evaluation_physical_net_load": _format_decimal(
                        receipt.evaluation_physical_net_load
                    ),
                    "evaluation_quality_adjusted_quantity": _format_decimal(
                        receipt.evaluation_quality_adjusted_quantity
                    ),
                    "source_evidence_valid": receipt.source_evidence_valid,
                    "physical_quantity": _format_decimal(physical),
                    "inventory_quantity": _format_decimal(inventory),
                    "quality_adjusted_quantity": _format_decimal(adjusted),
                },
            )
        )
    line_results: list[LineCalculation] = []
    for sequence_no, terms in enumerate(ordered_lines, start=1):
        items = line_receipts[terms.line_id]
        weighed_kg = sum(
            (
                Decimal(item.weighed_quantity_kg)
                for item in receipt_snapshots
                if (item.purchase_order_line_id or item.contract_line_id) == terms.line_id
            ),
            Decimal("0"),
        )
        inspected_kg = Decimal("0")
        for item in receipt_snapshots:
            if (item.purchase_order_line_id or item.contract_line_id) != terms.line_id:
                continue
            value = _safe_decimal(item.source_snapshot.get("evaluation_physical_net_load"))
            if value is not None:
                inspected_kg += value
        accepted_kg = sum(
            (
                Decimal(item.accepted_physical_quantity_kg)
                for item in receipt_snapshots
                if (item.purchase_order_line_id or item.contract_line_id) == terms.line_id
            ),
            Decimal("0"),
        )
        inventory_kg = sum(
            (
                Decimal(item.posted_inventory_quantity_kg)
                for item in receipt_snapshots
                if (item.purchase_order_line_id or item.contract_line_id) == terms.line_id
            ),
            Decimal("0"),
        )
        commercial_kg = sum(
            (
                Decimal(item.commercial_payable_quantity_kg)
                for item in receipt_snapshots
                if (item.purchase_order_line_id or item.contract_line_id) == terms.line_id
            ),
            Decimal("0"),
        )
        quality_deduction_kg = sum(
            (
                Decimal(item.quality_deduction_quantity_kg)
                for item in receipt_snapshots
                if (item.purchase_order_line_id or item.contract_line_id) == terms.line_id
            ),
            Decimal("0"),
        )
        contracted_exact = terms.contracted_quantity_kg
        allowed_exact = terms.allowed_quantity_kg
        received_exact = sum((Decimal(item.physical_quantity) for item in items), Decimal("0"))
        if received_exact > allowed_exact:
            discrepancies.append(
                _discrepancy(
                    key=f"over_receipt:{terms.line_id}",
                    discrepancy_type=DISCREPANCY_OVER_RECEIPT,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Received physical quantity exceeds the approved commitment "
                        "quantity/tolerance; excess requires authorized resolution."
                    ),
                    line_id=terms.line_id,
                    receipt_id=None,
                    expected=_format_decimal(_quantize_display_kg(allowed_exact)),
                    actual=_format_decimal(_quantize_display_kg(received_exact)),
                    difference=_format_decimal(
                        _quantize_display_kg(received_exact - allowed_exact)
                    ),
                    unit="KG",
                )
            )
        elif received_exact > contracted_exact:
            discrepancies.append(
                _discrepancy(
                    key=f"over_receipt_within_tolerance:{terms.line_id}",
                    discrepancy_type=DISCREPANCY_OVER_RECEIPT_WITHIN_TOLERANCE,
                    severity=SEVERITY_WARNING,
                    description=(
                        "Received physical quantity exceeds the strict contracted quantity "
                        "but remains within approved tolerance."
                    ),
                    line_id=terms.line_id,
                    receipt_id=None,
                    expected=_format_decimal(_quantize_display_kg(contracted_exact)),
                    actual=_format_decimal(_quantize_display_kg(received_exact)),
                    difference=_format_decimal(
                        _quantize_display_kg(received_exact - contracted_exact)
                    ),
                    unit="KG",
                )
            )
        if received_exact < contracted_exact:
            discrepancies.append(
                _discrepancy(
                    key=f"under_receipt:{terms.line_id}",
                    discrepancy_type=DISCREPANCY_UNDER_RECEIPT,
                    severity=SEVERITY_WARNING,
                    description=(
                        "Received physical quantity is below the contracted quantity; "
                        "outstanding quantity remains open."
                    ),
                    line_id=terms.line_id,
                    receipt_id=None,
                    expected=_format_decimal(_quantize_display_kg(contracted_exact)),
                    actual=_format_decimal(_quantize_display_kg(received_exact)),
                    difference=_format_decimal(
                        _quantize_display_kg(contracted_exact - received_exact)
                    ),
                    unit="KG",
                )
            )
        reversed_kg = reversed_by_line[terms.line_id]
        if reversed_kg > 0:
            discrepancies.append(
                _discrepancy(
                    key=f"reversed_receipt_excluded:{terms.line_id}",
                    discrepancy_type=DISCREPANCY_REVERSED_RECEIPT_EXCLUDED,
                    severity=SEVERITY_INFO,
                    description=(
                        "Reversed posted receipts are excluded from payable/received "
                        "aggregates and preserved as traceability information."
                    ),
                    line_id=terms.line_id,
                    receipt_id=None,
                    expected="0",
                    actual=_format_decimal(_quantize_display_kg(reversed_kg)),
                    difference=_format_decimal(_quantize_display_kg(reversed_kg)),
                    unit="KG",
                )
            )
        contract_terms = contract_map.get(terms.line_id)
        if (
            terms.line_type == LINE_SOURCE_PURCHASE_ORDER
            and contract_terms is not None
            and _price_mismatch(terms, contract_terms)
        ):
            discrepancies.append(
                _discrepancy(
                    key=f"contract_price_mismatch:{terms.line_id}",
                    discrepancy_type=DISCREPANCY_CONTRACT_PRICE_MISMATCH,
                    severity=SEVERITY_BLOCKING,
                    description=(
                        "Purchase-order line pricing differs from the linked contract line; "
                        "resolve the pricing discrepancy before approval."
                    ),
                    line_id=terms.line_id,
                    receipt_id=None,
                    expected=(
                        f"price={contract_terms.unit_price}|basis_qty="
                        f"{contract_terms.price_basis_quantity}|basis_factor="
                        f"{contract_terms.price_basis_unit_factor_snapshot}"
                    ),
                    actual=(
                        f"price={terms.unit_price}|basis_qty={terms.price_basis_quantity}|"
                        f"basis_factor={terms.price_basis_unit_factor_snapshot}"
                    ),
                    difference=_format_decimal(
                        Decimal(terms.unit_price) - Decimal(contract_terms.unit_price)
                    ),
                    unit=normalized_currency,
                )
            )
        gross_amount, gross_trace = compute_payable_amount(
            accepted_kg,
            price_basis_quantity=terms.price_basis_quantity,
            price_basis_unit_factor=terms.price_basis_unit_factor_snapshot,
            unit_price=terms.unit_price,
        )
        payable_amount, payable_trace = compute_payable_amount(
            commercial_kg,
            price_basis_quantity=terms.price_basis_quantity,
            price_basis_unit_factor=terms.price_basis_unit_factor_snapshot,
            unit_price=terms.unit_price,
        )
        adjustment_amount = gross_amount - payable_amount
        if adjustment_amount < 0:
            raise ReconciliationCalculationInvalidError(
                "Approved adjustment amount cannot be negative."
            )
        remaining = allowed_exact - received_exact
        if remaining < 0:
            remaining = Decimal("0")
        outstanding = contracted_exact - received_exact
        if outstanding < 0:
            outstanding = Decimal("0")
        over_received = received_exact - contracted_exact
        if over_received < 0:
            over_received = Decimal("0")
        line_adjustments = [item for item in adjustments if item.line_id == terms.line_id]
        pricing_snapshot: dict[str, Any] = dict(terms.pricing_snapshot())
        pricing_snapshot["gross_amount_trace"] = gross_trace
        pricing_snapshot["payable_amount_trace"] = payable_trace
        pricing_snapshot["contract_line_comparison"] = (
            None if contract_terms is None else contract_terms.pricing_snapshot()
        )
        line_results.append(
            LineCalculation(
                sequence_no=sequence_no,
                line_type=terms.line_type,
                line_id=terms.line_id,
                line_number=terms.line_number,
                contract_line_id=terms.contract_line_id,
                purchase_order_line_id=terms.purchase_order_line_id,
                product_id=terms.product_id,
                product_variant_id=terms.product_variant_id,
                contracted_quantity=Decimal(terms.contracted_quantity),
                unit_id=terms.unit_id,
                unit_code_snapshot=terms.unit_code_snapshot,
                unit_factor_snapshot=Decimal(terms.unit_factor_snapshot),
                price_basis_quantity=Decimal(terms.price_basis_quantity),
                price_basis_unit_id=terms.price_basis_unit_id,
                price_basis_unit_code_snapshot=terms.price_basis_unit_code_snapshot,
                price_basis_unit_factor_snapshot=Decimal(terms.price_basis_unit_factor_snapshot),
                dimension_code=terms.dimension_code,
                unit_price=Decimal(terms.unit_price),
                quantity_tolerance_percent=None
                if terms.quantity_tolerance_percent is None
                else Decimal(terms.quantity_tolerance_percent),
                currency=terms.currency,
                contracted_quantity_kg=_quantize_display_kg(contracted_exact),
                allowed_quantity_kg=_quantize_display_kg(allowed_exact),
                weighed_quantity_kg=_quantize_display_kg(weighed_kg),
                inspected_quantity_kg=_quantize_display_kg(inspected_kg),
                accepted_physical_quantity_kg=_quantize_display_kg(accepted_kg),
                posted_inventory_quantity_kg=_quantize_display_kg(inventory_kg),
                commercial_payable_quantity_kg=_quantize_display_kg(commercial_kg),
                quality_deduction_quantity_kg=_quantize_display_kg(quality_deduction_kg),
                remaining_contractual_quantity_kg=_quantize_display_kg(remaining),
                outstanding_quantity_kg=_quantize_display_kg(outstanding),
                over_received_quantity_kg=_quantize_display_kg(over_received),
                reversed_quantity_kg=_quantize_display_kg(reversed_kg),
                gross_commercial_amount=gross_amount,
                approved_adjustment_amount=adjustment_amount,
                proposed_payable_amount=payable_amount,
                pricing_snapshot=pricing_snapshot,
                adjustment_snapshot=[
                    {
                        "receipt_id": str(item.receipt_id),
                        "evaluation_id": None
                        if item.evaluation_id is None
                        else str(item.evaluation_id),
                        "sequence_no": item.sequence_no,
                        "rule_key": item.rule_key,
                        "policy_id": str(item.policy_id),
                        "policy_code": item.policy_code,
                        "policy_version": item.policy_version,
                        "policy_type": item.policy_type,
                        "parameter_id": None
                        if item.parameter_id is None
                        else str(item.parameter_id),
                        "calculation_basis": item.calculation_basis,
                        "basis_quantity": format(item.basis_quantity, "f"),
                        "deduction_quantity": format(item.deduction_quantity, "f"),
                        "explanation": item.explanation,
                        "affects": item.affects,
                    }
                    for item in line_adjustments
                ],
            )
        )

    deduped: dict[str, DiscrepancyDraft] = {}
    for draft in discrepancies:
        deduped.setdefault(draft.discrepancy_key, draft)
    discrepancies = list(deduped.values())
    discrepancies.sort(
        key=lambda draft: (
            {"blocking": 0, "warning": 1, "info": 2}.get(draft.severity, 3),
            draft.discrepancy_key,
        )
    )
    receipt_snapshots.sort(
        key=lambda item: (item.receipt_date, item.receipt_number, str(item.receipt_id))
    )
    adjustments.sort(
        key=lambda item: (str(item.line_id), str(item.receipt_id), item.sequence_no, item.rule_key)
    )
    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        total_gross = sum(
            (line.gross_commercial_amount for line in line_results), Decimal("0.00")
        ).quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
        total_adjustment = sum(
            (line.approved_adjustment_amount for line in line_results), Decimal("0.00")
        ).quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
        total_payable = sum(
            (line.proposed_payable_amount for line in line_results), Decimal("0.00")
        ).quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)
    if total_gross >= _MAX_MONEY or total_payable >= _MAX_MONEY:
        raise ReconciliationPricingInvalidError(
            "Reconciliation amount exceeds the supported envelope."
        )
    source_payload: dict[str, Any] = {
        "calculation_version": CALCULATION_VERSION,
        "currency": normalized_currency,
        "supplier_party_id": str(supplier_party_id),
        "lines": [line.pricing_snapshot for line in line_results],
        "receipts": [
            {
                "receipt_id": str(item.receipt_id),
                "receipt_number": item.receipt_number,
                "receipt_date": item.receipt_date.isoformat(),
                "source_snapshot": item.source_snapshot,
                "weighed_quantity_kg": format(item.weighed_quantity_kg, "f"),
                "accepted_physical_quantity_kg": format(item.accepted_physical_quantity_kg, "f"),
                "posted_inventory_quantity_kg": format(item.posted_inventory_quantity_kg, "f"),
                "commercial_payable_quantity_kg": format(item.commercial_payable_quantity_kg, "f"),
                "quality_deduction_quantity_kg": format(item.quality_deduction_quantity_kg, "f"),
            }
            for item in receipt_snapshots
        ],
        "reversed_quantities": {
            str(line_id): format(value, "f") for line_id, value in reversed_by_line.items()
        },
        "source_meta": source_meta or {},
    }
    fingerprint = canonical_fingerprint(source_payload)
    return ReconciliationCalculation(
        lines=tuple(line_results),
        receipts=tuple(receipt_snapshots),
        adjustments=tuple(adjustments),
        discrepancies=tuple(discrepancies),
        gross_commercial_amount=total_gross,
        approved_adjustment_amount=total_adjustment,
        proposed_payable_amount=total_payable,
        source_fingerprint=fingerprint,
        source_snapshot=source_payload,
    )
