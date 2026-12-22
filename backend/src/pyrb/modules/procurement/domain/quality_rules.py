"""Pure P3.3 quality inspection and commercial deduction rules.

No ORM, no HTTP, no infrastructure. The calculation engine is deterministic and
separate from persistence/API handlers.

Precision model (P0.3 D4 / P0.4 D10):
- quality percentages are percentage points (18.0 = 18%), scale <= 6, 0..100.
  Fractions (0.18) are NOT silently reinterpreted as 18%; callers use percent
  points explicitly. Percent-suffixed text, binary floats, bools, NaN/Infinity,
  and exponent forms are rejected.
- physical net load is the P3.2 canonical KG weight, scale 12, strictly positive.
- intermediates use Decimal context precision 28; final deduction lines are
  quantized half-even at the policy rounding scale (0..12, default 12).
- no bonus is awarded below reference moisture; no negative deduction; no
  deduction may exceed its basis; combined deductions may not exceed net load.

Supported policy types (bounded, explicitly configured):
- no_deduction
- moisture_direct_percentage_point
- dry_matter_equivalent
- impurity_percentage
- fixed_mass_deduction
- packaging_tare
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final

from pyrb.modules.procurement.domain.errors import (
    DeductionExceedsBasisError,
    DeductionPolicyInvalidError,
    DuplicateDeductionError,
    InvalidDeductionBasisError,
    InvalidPercentageError,
    InvalidTransitionError,
    MissingRequiredObservationError,
    NegativeAdjustedQuantityError,
    QualitySpecificationInvalidError,
    UnsupportedCalculationStrategyError,
)

# --- Lifecycles -------------------------------------------------------------

DOCUMENT_STATUS_DRAFT: Final = "draft"
DOCUMENT_STATUS_APPROVED: Final = "approved"
DOCUMENT_STATUS_ACTIVE: Final = "active"
DOCUMENT_STATUS_RETIRED: Final = "retired"
DOCUMENT_STATUSES: Final = frozenset(
    {
        DOCUMENT_STATUS_DRAFT,
        DOCUMENT_STATUS_APPROVED,
        DOCUMENT_STATUS_ACTIVE,
        DOCUMENT_STATUS_RETIRED,
    }
)
DOCUMENT_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    DOCUMENT_STATUS_DRAFT: frozenset({DOCUMENT_STATUS_APPROVED, DOCUMENT_STATUS_RETIRED}),
    DOCUMENT_STATUS_APPROVED: frozenset({DOCUMENT_STATUS_ACTIVE, DOCUMENT_STATUS_RETIRED}),
    DOCUMENT_STATUS_ACTIVE: frozenset({DOCUMENT_STATUS_RETIRED}),
    DOCUMENT_STATUS_RETIRED: frozenset(),
}

INSPECTION_STATUS_DRAFT: Final = "draft"
INSPECTION_STATUS_SAMPLING: Final = "sampling"
INSPECTION_STATUS_READY: Final = "ready_for_evaluation"
INSPECTION_STATUS_EVALUATED: Final = "evaluated"
INSPECTION_STATUS_PENDING_REVIEW: Final = "pending_review"
INSPECTION_STATUS_FINALIZED: Final = "finalized"
INSPECTION_STATUS_SUPERSEDED: Final = "superseded"
INSPECTION_STATUS_VOIDED: Final = "voided"
INSPECTION_STATUSES: Final = frozenset(
    {
        INSPECTION_STATUS_DRAFT,
        INSPECTION_STATUS_SAMPLING,
        INSPECTION_STATUS_READY,
        INSPECTION_STATUS_EVALUATED,
        INSPECTION_STATUS_PENDING_REVIEW,
        INSPECTION_STATUS_FINALIZED,
        INSPECTION_STATUS_SUPERSEDED,
        INSPECTION_STATUS_VOIDED,
    }
)
INSPECTION_EDITABLE_STATUSES: Final = frozenset(
    {
        INSPECTION_STATUS_DRAFT,
        INSPECTION_STATUS_SAMPLING,
        INSPECTION_STATUS_READY,
        INSPECTION_STATUS_EVALUATED,
        INSPECTION_STATUS_PENDING_REVIEW,
    }
)
INSPECTION_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    INSPECTION_STATUS_DRAFT: frozenset(
        {
            INSPECTION_STATUS_SAMPLING,
            INSPECTION_STATUS_READY,
            INSPECTION_STATUS_VOIDED,
        }
    ),
    INSPECTION_STATUS_SAMPLING: frozenset(
        {
            INSPECTION_STATUS_DRAFT,
            INSPECTION_STATUS_SAMPLING,
            INSPECTION_STATUS_READY,
            INSPECTION_STATUS_VOIDED,
        }
    ),
    INSPECTION_STATUS_READY: frozenset(
        {
            INSPECTION_STATUS_SAMPLING,
            INSPECTION_STATUS_EVALUATED,
            INSPECTION_STATUS_PENDING_REVIEW,
            INSPECTION_STATUS_VOIDED,
        }
    ),
    INSPECTION_STATUS_EVALUATED: frozenset(
        {
            INSPECTION_STATUS_SAMPLING,
            INSPECTION_STATUS_READY,
            INSPECTION_STATUS_PENDING_REVIEW,
            INSPECTION_STATUS_FINALIZED,
            INSPECTION_STATUS_SUPERSEDED,
            INSPECTION_STATUS_VOIDED,
        }
    ),
    INSPECTION_STATUS_PENDING_REVIEW: frozenset(
        {
            INSPECTION_STATUS_SAMPLING,
            INSPECTION_STATUS_READY,
            INSPECTION_STATUS_FINALIZED,
            INSPECTION_STATUS_SUPERSEDED,
            INSPECTION_STATUS_VOIDED,
        }
    ),
    INSPECTION_STATUS_FINALIZED: frozenset(
        {INSPECTION_STATUS_SUPERSEDED, INSPECTION_STATUS_VOIDED}
    ),
    INSPECTION_STATUS_SUPERSEDED: frozenset(),
    INSPECTION_STATUS_VOIDED: frozenset(),
}

# --- Representations --------------------------------------------------------

PERCENTAGE_KIND: Final = "percentage"
PERCENTAGE_SCALE: Final = 6
PERCENTAGE_MIN: Final = Decimal("0")
PERCENTAGE_MAX: Final = Decimal("100")
MASS_CANONICAL_UNIT_CODE: Final = "KG"
MASS_SCALE: Final = 12
MAX_MASS: Final = Decimal("1000000000000")
CALCULATION_PRECISION: Final = 28
CALCULATION_VERSION: Final = "p3.3-v1"
ROUNDING_MODE: Final = "half_even"
ROUNDING_SCALE: Final = 12
MAX_ROUNDING_SCALE: Final = 12
MAX_PACKAGING_QUANTITY: Final = 1_000_000

POLICY_NO_DEDUCTION: Final = "no_deduction"
POLICY_MOISTURE_DIRECT: Final = "moisture_direct_percentage_point"
POLICY_DRY_MATTER: Final = "dry_matter_equivalent"
POLICY_IMPURITY_PERCENTAGE: Final = "impurity_percentage"
POLICY_FIXED_MASS: Final = "fixed_mass_deduction"
POLICY_PACKAGING_TARE: Final = "packaging_tare"
POLICY_TYPES: Final = frozenset(
    {
        POLICY_NO_DEDUCTION,
        POLICY_MOISTURE_DIRECT,
        POLICY_DRY_MATTER,
        POLICY_IMPURITY_PERCENTAGE,
        POLICY_FIXED_MASS,
        POLICY_PACKAGING_TARE,
    }
)

BASIS_ORIGINAL: Final = "original_net_load"
BASIS_REMAINING: Final = "remaining_after_previous"
BASIS_TYPES: Final = frozenset({BASIS_ORIGINAL, BASIS_REMAINING})

AFFECTS_COMMERCIAL: Final = "commercial_quantity"
AFFECTS_BOTH: Final = "both"
AFFECTS_TYPES: Final = frozenset({AFFECTS_COMMERCIAL, AFFECTS_BOTH})

RECOMMENDATION_ACCEPTED: Final = "accepted"
RECOMMENDATION_CONDITIONAL: Final = "conditionally_accepted"
RECOMMENDATION_REJECTED: Final = "rejected"
RECOMMENDATION_REVIEW: Final = "requires_review"
RECOMMENDATIONS: Final = frozenset(
    {
        RECOMMENDATION_ACCEPTED,
        RECOMMENDATION_CONDITIONAL,
        RECOMMENDATION_REJECTED,
        RECOMMENDATION_REVIEW,
    }
)

_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,39}$")
_PLAIN_DECIMAL_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")


def normalize_quality_code(value: Any, *, field: str = "code") -> str:
    if not isinstance(value, str):
        raise QualitySpecificationInvalidError(f"{field} must be a string.")
    cleaned = value.strip().upper()
    if not cleaned or not _CODE_RE.match(cleaned):
        raise QualitySpecificationInvalidError(
            f"{field} must be 1-40 characters of A-Z, 0-9, '.', '_', '/' or '-'."
        )
    return cleaned


def validate_percentage(
    raw: Any,
    *,
    field: str = "value",
    decimal_places: int = PERCENTAGE_SCALE,
    min_value: Decimal = PERCENTAGE_MIN,
    max_value: Decimal = PERCENTAGE_MAX,
) -> Decimal:
    """Parse an explicit percentage-point value (18 = 18%)."""
    if isinstance(raw, bool):
        raise InvalidPercentageError(f"{field} must not be a boolean.")
    if isinstance(raw, float):
        raise InvalidPercentageError(f"{field} must be a decimal string or integer.")
    if isinstance(raw, Decimal):
        value = raw
    elif isinstance(raw, int):
        value = Decimal(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not _PLAIN_DECIMAL_RE.match(text):
            raise InvalidPercentageError(
                f"{field} must be a plain non-negative decimal percentage-point value."
            )
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise InvalidPercentageError(f"{field} is not a valid decimal.") from exc
    else:
        raise InvalidPercentageError(f"{field} must be a decimal string or integer.")
    if not value.is_finite():
        raise InvalidPercentageError(f"{field} must be finite.")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -decimal_places:
        raise InvalidPercentageError(f"{field} exceeds {decimal_places} decimal places.")
    if value < min_value or value > max_value:
        raise InvalidPercentageError(
            f"{field} must be between {min_value} and {max_value} percentage points."
        )
    return value


def validate_positive_mass(raw: Any, *, field: str) -> Decimal:
    if isinstance(raw, bool):
        raise InvalidDeductionBasisError(f"{field} must not be a boolean.")
    if isinstance(raw, float):
        raise InvalidDeductionBasisError(f"{field} must be a decimal string or integer.")
    try:
        if isinstance(raw, Decimal):
            value = raw
        elif isinstance(raw, int):
            value = Decimal(raw)
        elif isinstance(raw, str):
            value = Decimal(raw.strip())
        else:
            raise InvalidDeductionBasisError(f"{field} must be a decimal string or integer.")
    except InvalidOperation as exc:
        raise InvalidDeductionBasisError(f"{field} is not a valid decimal.") from exc
    if not value.is_finite():
        raise InvalidDeductionBasisError(f"{field} must be finite.")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MASS_SCALE:
        raise InvalidDeductionBasisError(f"{field} exceeds {MASS_SCALE} decimal places.")
    if value <= 0 or value >= MAX_MASS:
        raise InvalidDeductionBasisError(f"{field} must be strictly positive and supported.")
    return value


def validate_percentage_range(
    *,
    min_value: Decimal,
    max_value: Decimal,
    decimal_places: int,
    field_prefix: str = "parameter",
) -> None:
    if decimal_places < 0 or decimal_places > PERCENTAGE_SCALE:
        raise InvalidPercentageError(
            f"{field_prefix} decimal_places must be between 0 and {PERCENTAGE_SCALE}."
        )
    if min_value < PERCENTAGE_MIN or max_value > PERCENTAGE_MAX or min_value > max_value:
        raise InvalidPercentageError(
            f"{field_prefix} range must satisfy 0 <= min_value <= max_value <= 100."
        )


def validate_effective_dates(effective_from: date, effective_to: date | None) -> None:
    if effective_to is not None and effective_to < effective_from:
        raise QualitySpecificationInvalidError("effective_to must not precede effective_from.")


def effective_on(
    *,
    effective_from: date,
    effective_to: date | None,
    on_date: date,
) -> bool:
    if on_date < effective_from:
        return False
    return effective_to is None or on_date <= effective_to


def assert_document_transition(current: str, target: str) -> None:
    if target not in DOCUMENT_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(f"Transition from {current!r} to {target!r} is not permitted.")


def assert_inspection_transition(current: str, target: str) -> None:
    if target == current:
        return
    if target not in INSPECTION_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(f"Transition from {current!r} to {target!r} is not permitted.")


def validate_policy_definition(
    *,
    policy_type: str,
    parameter_id: Any,
    reference_value: Decimal | None,
    calculation_basis: str,
    fixed_mass_kg: Decimal | None,
    tare_per_package_kg: Decimal | None,
    rounding_scale: int,
    affects: str,
) -> None:
    if policy_type not in POLICY_TYPES:
        raise UnsupportedCalculationStrategyError("Unsupported deduction policy type.")
    if calculation_basis not in BASIS_TYPES:
        raise UnsupportedCalculationStrategyError("Unsupported calculation basis.")
    if affects not in AFFECTS_TYPES:
        raise DeductionPolicyInvalidError("affects must be 'commercial_quantity' or 'both'.")
    if not isinstance(rounding_scale, int) or isinstance(rounding_scale, bool):
        raise DeductionPolicyInvalidError("rounding_scale must be an integer.")
    if rounding_scale < 0 or rounding_scale > MAX_ROUNDING_SCALE:
        raise DeductionPolicyInvalidError(
            f"rounding_scale must be between 0 and {MAX_ROUNDING_SCALE}."
        )
    if policy_type == POLICY_PACKAGING_TARE:
        if parameter_id is not None:
            raise DeductionPolicyInvalidError(
                "A packaging policy must not reference a quality parameter."
            )
        if reference_value is not None or fixed_mass_kg is not None:
            raise DeductionPolicyInvalidError("A packaging policy uses only tare_per_package_kg.")
        if tare_per_package_kg is None or tare_per_package_kg <= 0:
            raise DeductionPolicyInvalidError(
                "A packaging policy requires a positive tare_per_package_kg."
            )
        if calculation_basis != BASIS_ORIGINAL:
            raise UnsupportedCalculationStrategyError(
                "Packaging tare is applied to the original physical net load."
            )
        return
    if parameter_id is None:
        raise DeductionPolicyInvalidError(
            "This deduction policy type requires an applicable quality parameter."
        )
    if tare_per_package_kg is not None:
        raise DeductionPolicyInvalidError(
            "tare_per_package_kg is only valid for packaging policies."
        )
    if policy_type == POLICY_NO_DEDUCTION:
        if reference_value is not None or fixed_mass_kg is not None:
            raise DeductionPolicyInvalidError(
                "A no-deduction policy does not take a reference or fixed mass."
            )
        return
    if policy_type in (POLICY_MOISTURE_DIRECT, POLICY_DRY_MATTER):
        if calculation_basis != BASIS_ORIGINAL:
            raise UnsupportedCalculationStrategyError(
                "Moisture policies are applied to the original physical net load."
            )
        if fixed_mass_kg is not None:
            raise DeductionPolicyInvalidError("A moisture policy does not take a fixed mass.")
        if reference_value is None:
            raise DeductionPolicyInvalidError(
                "A moisture policy requires a reference_value percentage."
            )
        if policy_type == POLICY_DRY_MATTER and reference_value >= PERCENTAGE_MAX:
            raise InvalidPercentageError(
                "Dry-matter reference moisture must be strictly below 100%."
            )
        return
    if policy_type == POLICY_IMPURITY_PERCENTAGE:
        if reference_value is not None or fixed_mass_kg is not None:
            raise DeductionPolicyInvalidError(
                "An impurity percentage policy uses the observed percentage only."
            )
        return
    if policy_type == POLICY_FIXED_MASS:
        if reference_value is not None:
            raise DeductionPolicyInvalidError(
                "A fixed mass deduction does not take a reference percentage."
            )
        if fixed_mass_kg is None or fixed_mass_kg <= 0:
            raise DeductionPolicyInvalidError(
                "A fixed mass deduction requires a positive fixed_mass_kg."
            )
        return
    raise UnsupportedCalculationStrategyError("Unsupported deduction policy type.")


def validate_requirement_thresholds(
    *,
    reference_value: Decimal | None,
    min_acceptable: Decimal | None,
    max_acceptable: Decimal | None,
    warning_threshold: Decimal | None,
    rejection_threshold: Decimal | None,
) -> None:
    values = {
        "reference_value": reference_value,
        "min_acceptable": min_acceptable,
        "max_acceptable": max_acceptable,
        "warning_threshold": warning_threshold,
        "rejection_threshold": rejection_threshold,
    }
    for name, value in values.items():
        if value is not None and (value < PERCENTAGE_MIN or value > PERCENTAGE_MAX):
            raise InvalidPercentageError(f"{name} must be between 0 and 100 percentage points.")
    if (
        min_acceptable is not None
        and max_acceptable is not None
        and min_acceptable > max_acceptable
    ):
        raise QualitySpecificationInvalidError("min_acceptable must not exceed max_acceptable.")
    if (
        max_acceptable is not None
        and rejection_threshold is not None
        and rejection_threshold < max_acceptable
    ):
        raise QualitySpecificationInvalidError(
            "rejection_threshold must not be lower than max_acceptable."
        )


@dataclass(frozen=True)
class PolicyRule:
    id: str
    code: str
    version: int
    policy_type: str
    parameter_id: str | None
    reference_value: Decimal | None
    calculation_basis: str
    fixed_mass_kg: Decimal | None
    tare_per_package_kg: Decimal | None
    rounding_scale: int
    affects: str


@dataclass(frozen=True)
class RequirementRule:
    sequence_no: int
    parameter_id: str
    parameter_code: str
    parameter_name: str
    parameter_min_value: Decimal
    parameter_max_value: Decimal
    parameter_decimal_places: int
    required: bool
    reference_value: Decimal | None
    min_acceptable: Decimal | None
    max_acceptable: Decimal | None
    warning_threshold: Decimal | None
    rejection_threshold: Decimal | None
    policy: PolicyRule | None


@dataclass(frozen=True)
class ObservationValue:
    parameter_id: str
    parameter_code: str
    sample_id: str
    observation_id: str
    value: Decimal


@dataclass(frozen=True)
class DeductionLineResult:
    sequence_no: int
    rule_key: str
    policy: PolicyRule
    parameter_id: str | None
    parameter_code: str | None
    calculation_basis: str
    basis_quantity: Decimal
    unrounded_amount: Decimal
    deduction_amount: Decimal
    explanation: str
    affects: str


@dataclass(frozen=True)
class EvaluationResult:
    physical_net_load: Decimal
    total_deduction: Decimal
    quality_adjusted_quantity: Decimal
    recommendation: str
    warnings: tuple[str, ...]
    deduction_lines: tuple[DeductionLineResult, ...]
    mandatory_rejection: bool
    calculation_version: str


def _quantize(value: Decimal, scale: int) -> Decimal:
    quantum = Decimal(1).scaleb(-scale)
    try:
        with localcontext() as ctx:
            ctx.prec = 40
            return value.quantize(quantum, rounding=ROUND_HALF_EVEN)
    except InvalidOperation as exc:
        raise InvalidPercentageError("Calculation result cannot be represented.") from exc


def _validate_net_load(physical_net_load: Decimal) -> Decimal:
    if not isinstance(physical_net_load, Decimal):
        raise InvalidDeductionBasisError("Physical net load must be a Decimal.")
    if not physical_net_load.is_finite() or physical_net_load <= 0:
        raise InvalidDeductionBasisError("Physical net load must be positive and finite.")
    exponent = physical_net_load.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MASS_SCALE:
        raise InvalidDeductionBasisError(f"Physical net load exceeds {MASS_SCALE} decimal places.")
    if physical_net_load >= MAX_MASS:
        raise InvalidDeductionBasisError("Physical net load exceeds the supported envelope.")
    return physical_net_load


def _validate_policy_rule(policy: PolicyRule) -> None:
    if policy.policy_type not in POLICY_TYPES:
        raise UnsupportedCalculationStrategyError("Unsupported deduction policy type.")
    if policy.calculation_basis not in BASIS_TYPES:
        raise UnsupportedCalculationStrategyError("Unsupported calculation basis.")
    if policy.affects not in AFFECTS_TYPES:
        raise UnsupportedCalculationStrategyError("Unsupported policy effect.")
    if policy.rounding_scale < 0 or policy.rounding_scale > MAX_ROUNDING_SCALE:
        raise DeductionPolicyInvalidError("Policy rounding scale is outside 0..12.")
    if policy.policy_type in (POLICY_MOISTURE_DIRECT, POLICY_DRY_MATTER):
        if policy.calculation_basis != BASIS_ORIGINAL:
            raise UnsupportedCalculationStrategyError(
                "Moisture policies require the original physical net load basis."
            )
        if policy.reference_value is None:
            raise DeductionPolicyInvalidError("Moisture policy requires a reference value.")
        if policy.reference_value < PERCENTAGE_MIN or policy.reference_value > PERCENTAGE_MAX:
            raise InvalidPercentageError("Moisture reference must be between 0 and 100.")
        if policy.policy_type == POLICY_DRY_MATTER and policy.reference_value >= PERCENTAGE_MAX:
            raise InvalidPercentageError("Dry-matter reference must be below 100%.")
    if policy.policy_type == POLICY_FIXED_MASS and (
        policy.fixed_mass_kg is None or policy.fixed_mass_kg <= 0
    ):
        raise DeductionPolicyInvalidError("Fixed mass policy requires positive mass.")
    if policy.policy_type == POLICY_PACKAGING_TARE:
        if policy.calculation_basis != BASIS_ORIGINAL:
            raise UnsupportedCalculationStrategyError(
                "Packaging tare requires the original physical net load basis."
            )
        if policy.tare_per_package_kg is None or policy.tare_per_package_kg <= 0:
            raise DeductionPolicyInvalidError("Packaging policy requires positive tare.")


def _deduction_for_rule(
    policy: PolicyRule,
    *,
    net_load: Decimal,
    basis_quantity: Decimal,
    observed: Decimal,
) -> tuple[Decimal, str]:
    if policy.policy_type == POLICY_NO_DEDUCTION:
        return Decimal(0), "no_deduction"
    if policy.policy_type == POLICY_MOISTURE_DIRECT:
        if policy.reference_value is None:
            raise DeductionPolicyInvalidError("Moisture policy requires a reference value.")
        reference = policy.reference_value
        excess = observed - reference
        if excess <= 0:
            return (
                Decimal(0),
                f"observed {observed} <= reference {reference}: no bonus/no deduction",
            )
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            amount = (net_load * excess) / Decimal("100")
        return (
            amount,
            f"net_load {net_load} * max(0, {observed} - {reference}) / 100",
        )
    if policy.policy_type == POLICY_DRY_MATTER:
        if policy.reference_value is None:
            raise DeductionPolicyInvalidError("Dry-matter policy requires a reference value.")
        reference = policy.reference_value
        if observed <= reference:
            return (
                Decimal(0),
                f"observed {observed} <= reference {reference}: no bonus/no deduction",
            )
        if reference >= PERCENTAGE_MAX:
            raise InvalidDeductionBasisError("Dry-matter reference must be below 100%.")
        denominator = Decimal("100") - reference
        if denominator <= 0:
            raise InvalidDeductionBasisError("Dry-matter denominator must be positive.")
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            numerator = Decimal("100") - observed
            if numerator <= 0:
                amount = net_load
            else:
                equivalent = (net_load * numerator) / denominator
                amount = net_load - equivalent
        if amount < 0:
            amount = Decimal(0)
        return (
            amount,
            f"net_load {net_load} - net_load * (100 - {observed}) / (100 - {reference})",
        )
    if policy.policy_type == POLICY_IMPURITY_PERCENTAGE:
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            amount = (basis_quantity * observed) / Decimal("100")
        return amount, f"basis {basis_quantity} * {observed} / 100"
    if policy.policy_type == POLICY_FIXED_MASS:
        if policy.fixed_mass_kg is None:
            raise DeductionPolicyInvalidError("Fixed mass policy requires a positive mass.")
        return policy.fixed_mass_kg, f"fixed_mass_kg {policy.fixed_mass_kg}"
    raise UnsupportedCalculationStrategyError("Unsupported deduction policy type.")


def evaluate_quality(
    *,
    physical_net_load: Decimal,
    requirements: list[RequirementRule] | tuple[RequirementRule, ...],
    observations: dict[str, ObservationValue],
    packaging_policy: PolicyRule | None = None,
    packaging_quantity: int | None = None,
) -> EvaluationResult:
    """Apply specification thresholds and explicit deduction rules deterministically."""
    net = _validate_net_load(physical_net_load)
    ordered = sorted(requirements, key=lambda item: (item.sequence_no, item.parameter_id))
    seen_sequences: set[int] = set()
    seen_parameters: set[str] = set()
    seen_policies: set[str] = set()
    for requirement in ordered:
        if requirement.sequence_no < 1 or requirement.sequence_no in seen_sequences:
            raise QualitySpecificationInvalidError(
                "Requirement sequence numbers must be positive and unique."
            )
        seen_sequences.add(requirement.sequence_no)
        if requirement.parameter_id in seen_parameters:
            raise QualitySpecificationInvalidError(
                "A specification may require a parameter only once."
            )
        seen_parameters.add(requirement.parameter_id)
        if requirement.policy is not None:
            _validate_policy_rule(requirement.policy)
            if requirement.policy.policy_type == POLICY_PACKAGING_TARE:
                raise UnsupportedCalculationStrategyError(
                    "Packaging tare cannot be attached to a parameter requirement."
                )
            if requirement.policy.parameter_id != requirement.parameter_id:
                raise InvalidDeductionBasisError(
                    "Policy parameter does not match the requirement parameter."
                )
            if requirement.policy.id in seen_policies:
                raise DuplicateDeductionError()
            seen_policies.add(requirement.policy.id)
    if packaging_policy is not None:
        _validate_policy_rule(packaging_policy)
        if packaging_policy.policy_type != POLICY_PACKAGING_TARE:
            raise UnsupportedCalculationStrategyError(
                "The packaging policy must have policy_type 'packaging_tare'."
            )
        if packaging_policy.parameter_id is not None:
            raise DeductionPolicyInvalidError(
                "A packaging policy must not reference a quality parameter."
            )
        if packaging_policy.id in seen_policies:
            raise DuplicateDeductionError()
        seen_policies.add(packaging_policy.id)
    if packaging_policy is None and packaging_quantity is not None:
        raise InvalidDeductionBasisError(
            "packaging_quantity was supplied but no packaging policy applies."
        )
    if packaging_policy is not None:
        if packaging_quantity is None:
            raise MissingRequiredObservationError(
                "packaging_quantity is required by the applicable packaging policy."
            )
        if (
            isinstance(packaging_quantity, bool)
            or not isinstance(packaging_quantity, int)
            or packaging_quantity < 1
            or packaging_quantity > MAX_PACKAGING_QUANTITY
        ):
            raise InvalidDeductionBasisError(
                f"packaging_quantity must be an integer between 1 and {MAX_PACKAGING_QUANTITY}."
            )

    missing: list[str] = []
    validated_observations: dict[str, ObservationValue] = {}
    for requirement in ordered:
        observation = observations.get(requirement.parameter_id)
        if observation is None:
            if requirement.required or requirement.policy is not None:
                missing.append(requirement.parameter_code)
            continue
        if observation.parameter_id != requirement.parameter_id:
            raise InvalidDeductionBasisError("Observation parameter mismatch.")
        value = validate_percentage(
            observation.value,
            field=f"{requirement.parameter_code}.value",
            decimal_places=requirement.parameter_decimal_places,
            min_value=requirement.parameter_min_value,
            max_value=requirement.parameter_max_value,
        )
        validated_observations[requirement.parameter_id] = ObservationValue(
            parameter_id=observation.parameter_id,
            parameter_code=observation.parameter_code,
            sample_id=observation.sample_id,
            observation_id=observation.observation_id,
            value=value,
        )
    if missing:
        raise MissingRequiredObservationError(
            "Missing required quality observations: " + ", ".join(sorted(missing))
        )

    warnings: list[str] = []
    mandatory_rejection = False
    conditional = False
    requires_review = False
    for requirement in ordered:
        observation = validated_observations.get(requirement.parameter_id)
        if observation is None:
            if not requirement.required and requirement.policy is None:
                warnings.append(f"optional:{requirement.parameter_code}:missing")
            continue
        value = observation.value
        if requirement.rejection_threshold is not None and value > requirement.rejection_threshold:
            mandatory_rejection = True
            warnings.append(f"rejected:{requirement.parameter_code}:rejection_threshold")
        elif requirement.min_acceptable is not None and value < requirement.min_acceptable:
            mandatory_rejection = True
            warnings.append(f"rejected:{requirement.parameter_code}:below_min_acceptable")
        elif requirement.max_acceptable is not None and value > requirement.max_acceptable:
            conditional = True
            warnings.append(f"conditional:{requirement.parameter_code}:above_max_acceptable")
        if requirement.warning_threshold is not None and value > requirement.warning_threshold:
            warnings.append(f"warning:{requirement.parameter_code}:warning_threshold")

    running_quantity = net
    total_deduction = Decimal(0)
    deduction_lines: list[DeductionLineResult] = []
    for requirement in ordered:
        policy = requirement.policy
        if policy is None:
            continue
        observation = validated_observations[requirement.parameter_id]
        if policy.calculation_basis == BASIS_ORIGINAL:
            basis_quantity = net
        elif policy.calculation_basis == BASIS_REMAINING:
            basis_quantity = running_quantity
        else:
            raise InvalidDeductionBasisError("Unsupported deduction calculation basis.")
        unrounded, explanation = _deduction_for_rule(
            policy,
            net_load=net,
            basis_quantity=basis_quantity,
            observed=observation.value,
        )
        if unrounded < 0:
            raise InvalidDeductionBasisError("A deduction amount cannot be negative.")
        deduction_amount = _quantize(unrounded, policy.rounding_scale)
        if deduction_amount < 0:
            raise InvalidDeductionBasisError("A deduction amount cannot be negative.")
        if deduction_amount > basis_quantity:
            raise DeductionExceedsBasisError(
                f"Deduction {deduction_amount} exceeds basis {basis_quantity} "
                f"for policy {policy.code} v{policy.version}."
            )
        if deduction_amount > running_quantity:
            raise NegativeAdjustedQuantityError()
        running_quantity -= deduction_amount
        total_deduction += deduction_amount
        if policy.affects == AFFECTS_BOTH and deduction_amount > 0:
            requires_review = True
        deduction_lines.append(
            DeductionLineResult(
                sequence_no=requirement.sequence_no,
                rule_key=f"policy:{policy.id}",
                policy=policy,
                parameter_id=requirement.parameter_id,
                parameter_code=requirement.parameter_code,
                calculation_basis=policy.calculation_basis,
                basis_quantity=basis_quantity,
                unrounded_amount=unrounded,
                deduction_amount=deduction_amount,
                explanation=explanation,
                affects=policy.affects,
            )
        )

    if packaging_policy is not None:
        if packaging_quantity is None or packaging_policy.tare_per_package_kg is None:
            raise MissingRequiredObservationError(
                "packaging_quantity and tare_per_package_kg are required."
            )
        basis_quantity = net
        with localcontext() as ctx:
            ctx.prec = CALCULATION_PRECISION
            unrounded = packaging_policy.tare_per_package_kg * Decimal(packaging_quantity)
        deduction_amount = _quantize(unrounded, packaging_policy.rounding_scale)
        if deduction_amount > basis_quantity:
            raise DeductionExceedsBasisError(
                "Packaging tare deduction exceeds the original physical net load."
            )
        if deduction_amount > running_quantity:
            raise NegativeAdjustedQuantityError()
        running_quantity -= deduction_amount
        total_deduction += deduction_amount
        if packaging_policy.affects == AFFECTS_BOTH and deduction_amount > 0:
            requires_review = True
        next_sequence = (ordered[-1].sequence_no if ordered else 0) + 1
        deduction_lines.append(
            DeductionLineResult(
                sequence_no=next_sequence,
                rule_key=f"packaging:{packaging_policy.id}",
                policy=packaging_policy,
                parameter_id=None,
                parameter_code=None,
                calculation_basis=BASIS_ORIGINAL,
                basis_quantity=basis_quantity,
                unrounded_amount=unrounded,
                deduction_amount=deduction_amount,
                explanation=(
                    f"{packaging_quantity} packages * {packaging_policy.tare_per_package_kg} kg"
                ),
                affects=packaging_policy.affects,
            )
        )

    total = _quantize(total_deduction, ROUNDING_SCALE)
    adjusted = _quantize(net - total, ROUNDING_SCALE)
    if adjusted < 0:
        raise NegativeAdjustedQuantityError()
    if mandatory_rejection:
        recommendation = RECOMMENDATION_REJECTED
    elif requires_review:
        recommendation = RECOMMENDATION_REVIEW
    elif conditional:
        recommendation = RECOMMENDATION_CONDITIONAL
    else:
        recommendation = RECOMMENDATION_ACCEPTED
    return EvaluationResult(
        physical_net_load=net,
        total_deduction=total,
        quality_adjusted_quantity=adjusted,
        recommendation=recommendation,
        warnings=tuple(warnings),
        deduction_lines=tuple(deduction_lines),
        mandatory_rejection=mandatory_rejection,
        calculation_version=CALCULATION_VERSION,
    )
