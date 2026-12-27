"""P3.3 pure quality/deduction engine tests. No database, no HTTP.

Expected values are independent hand calculations for the explicit policies
below; they are illustrative test policies, never universal rice-mill rules.
"""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

import pytest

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
from pyrb.modules.procurement.domain.quality_rules import (
    AFFECTS_BOTH,
    AFFECTS_COMMERCIAL,
    BASIS_ORIGINAL,
    BASIS_REMAINING,
    DOCUMENT_STATUS_ACTIVE,
    DOCUMENT_STATUS_APPROVED,
    DOCUMENT_STATUS_DRAFT,
    DOCUMENT_STATUS_RETIRED,
    INSPECTION_STATUS_EVALUATED,
    INSPECTION_STATUS_FINALIZED,
    INSPECTION_STATUS_PENDING_REVIEW,
    INSPECTION_STATUS_READY,
    INSPECTION_STATUS_SAMPLING,
    INSPECTION_STATUS_SUPERSEDED,
    INSPECTION_STATUS_VOIDED,
    POLICY_DRY_MATTER,
    POLICY_FIXED_MASS,
    POLICY_IMPURITY_PERCENTAGE,
    POLICY_MOISTURE_DIRECT,
    POLICY_NO_DEDUCTION,
    POLICY_PACKAGING_TARE,
    RECOMMENDATION_ACCEPTED,
    RECOMMENDATION_CONDITIONAL,
    RECOMMENDATION_REJECTED,
    RECOMMENDATION_REVIEW,
    ObservationValue,
    PolicyRule,
    RequirementRule,
    assert_document_transition,
    assert_inspection_transition,
    effective_on,
    evaluate_quality,
    normalize_quality_code,
    validate_effective_dates,
    validate_percentage,
    validate_percentage_range,
    validate_policy_definition,
    validate_positive_mass,
    validate_requirement_thresholds,
)


def _policy(
    policy_type: str,
    *,
    policy_id: str = "policy-1",
    code: str = "P1",
    version: int = 1,
    parameter_id: str | None = "moisture",
    reference: str | None = None,
    basis: str = BASIS_ORIGINAL,
    fixed_mass: str | None = None,
    tare: str | None = None,
    affects: str = AFFECTS_COMMERCIAL,
    rounding_scale: int = 12,
) -> PolicyRule:
    return PolicyRule(
        id=policy_id,
        code=code,
        version=version,
        policy_type=policy_type,
        parameter_id=parameter_id,
        reference_value=None if reference is None else Decimal(reference),
        calculation_basis=basis,
        fixed_mass_kg=None if fixed_mass is None else Decimal(fixed_mass),
        tare_per_package_kg=None if tare is None else Decimal(tare),
        rounding_scale=rounding_scale,
        affects=affects,
    )


def _requirement(
    policy: PolicyRule | None,
    *,
    sequence: int = 1,
    parameter_id: str = "moisture",
    parameter_code: str = "MOISTURE",
    required: bool = True,
    min_acceptable: str | None = None,
    max_acceptable: str | None = None,
    warning: str | None = None,
    rejection: str | None = None,
) -> RequirementRule:
    return RequirementRule(
        sequence_no=sequence,
        parameter_id=parameter_id,
        parameter_code=parameter_code,
        parameter_name=parameter_code.title(),
        parameter_min_value=Decimal("0"),
        parameter_max_value=Decimal("100"),
        parameter_decimal_places=6,
        required=required,
        reference_value=None,
        min_acceptable=None if min_acceptable is None else Decimal(min_acceptable),
        max_acceptable=None if max_acceptable is None else Decimal(max_acceptable),
        warning_threshold=None if warning is None else Decimal(warning),
        rejection_threshold=None if rejection is None else Decimal(rejection),
        policy=policy,
    )


def _obs(
    value,
    *,
    parameter_id: str = "moisture",
    code: str = "MOISTURE",
    sample_id: str = "sample-1",
    observation_id: str = "obs-1",
) -> ObservationValue:
    try:
        parsed = Decimal(value)
    except Exception:
        parsed = value
    return ObservationValue(
        parameter_id=parameter_id,
        parameter_code=code,
        sample_id=sample_id,
        observation_id=observation_id,
        value=parsed,
    )


# --- Percentage and numeric representation ---------------------------------


def test_percentage_representation_is_explicit_points() -> None:
    assert validate_percentage("18") == Decimal("18")
    assert validate_percentage("18.500000") == Decimal("18.500000")
    assert validate_percentage(0) == Decimal("0")
    for bad in ("18%", "0.18%", "1e2", "-1", "100.0000001", "NaN", "Infinity", " 1,5 "):
        with pytest.raises(InvalidPercentageError):
            validate_percentage(bad)
    for bad in (True, 0.18, [18], None):
        with pytest.raises(InvalidPercentageError):
            validate_percentage(bad)
    with pytest.raises(InvalidPercentageError):
        validate_percentage("100.1")
    with pytest.raises(InvalidPercentageError):
        validate_percentage("-0.1")


def test_percentage_range_and_positive_mass_validation() -> None:
    validate_percentage_range(min_value=Decimal("0"), max_value=Decimal("100"), decimal_places=6)
    with pytest.raises(InvalidPercentageError):
        validate_percentage_range(
            min_value=Decimal("-1"), max_value=Decimal("100"), decimal_places=6
        )
    with pytest.raises(InvalidPercentageError):
        validate_percentage_range(
            min_value=Decimal("0"), max_value=Decimal("100"), decimal_places=7
        )
    assert validate_positive_mass("0.050000000000", field="tare") == Decimal("0.05")
    for bad in ("0", "-1", "NaN", "Infinity", 0.5, True, "1000000"):
        with pytest.raises(InvalidDeductionBasisError):
            validate_positive_mass(bad, field="tare")
    assert validate_positive_mass("999999.999999999999", field="tare") == Decimal(
        "999999.999999999999"
    )


def test_quality_code_normalization() -> None:
    assert normalize_quality_code(" moisture ") == "MOISTURE"
    assert normalize_quality_code("foreign-matter") == "FOREIGN-MATTER"
    for bad in ("", "!", "A" * 41, 123, None):
        with pytest.raises(QualitySpecificationInvalidError):
            normalize_quality_code(bad)


def test_effective_date_window_boundaries_are_inclusive() -> None:
    start = date(2026, 1, 1)
    end = date(2026, 1, 31)
    assert effective_on(effective_from=start, effective_to=end, on_date=start)
    assert effective_on(effective_from=start, effective_to=end, on_date=end)
    assert not effective_on(effective_from=start, effective_to=end, on_date=date(2025, 12, 31))
    assert not effective_on(effective_from=start, effective_to=end, on_date=date(2026, 2, 1))
    validate_effective_dates(start, end)
    validate_effective_dates(start, None)
    with pytest.raises(QualitySpecificationInvalidError):
        validate_effective_dates(end, start)


# --- Policy validation ------------------------------------------------------


def test_supported_policy_types_and_parameters_are_bounded() -> None:
    validate_policy_definition(
        policy_type=POLICY_MOISTURE_DIRECT,
        parameter_id="p",
        reference_value=Decimal("14"),
        calculation_basis=BASIS_ORIGINAL,
        fixed_mass_kg=None,
        tare_per_package_kg=None,
        rounding_scale=12,
        affects=AFFECTS_COMMERCIAL,
    )
    validate_policy_definition(
        policy_type=POLICY_PACKAGING_TARE,
        parameter_id=None,
        reference_value=None,
        calculation_basis=BASIS_ORIGINAL,
        fixed_mass_kg=None,
        tare_per_package_kg=Decimal("0.05"),
        rounding_scale=12,
        affects=AFFECTS_COMMERCIAL,
    )
    with pytest.raises(UnsupportedCalculationStrategyError):
        validate_policy_definition(
            policy_type="arbitrary_formula",
            parameter_id="p",
            reference_value=None,
            calculation_basis=BASIS_ORIGINAL,
            fixed_mass_kg=None,
            tare_per_package_kg=None,
            rounding_scale=12,
            affects=AFFECTS_COMMERCIAL,
        )
    with pytest.raises(InvalidPercentageError):
        validate_policy_definition(
            policy_type=POLICY_DRY_MATTER,
            parameter_id="p",
            reference_value=Decimal("100"),
            calculation_basis=BASIS_ORIGINAL,
            fixed_mass_kg=None,
            tare_per_package_kg=None,
            rounding_scale=12,
            affects=AFFECTS_COMMERCIAL,
        )
    with pytest.raises(DeductionPolicyInvalidError):
        validate_policy_definition(
            policy_type=POLICY_PACKAGING_TARE,
            parameter_id="p",
            reference_value=None,
            calculation_basis=BASIS_ORIGINAL,
            fixed_mass_kg=None,
            tare_per_package_kg=Decimal("0.05"),
            rounding_scale=12,
            affects=AFFECTS_COMMERCIAL,
        )


def test_requirement_threshold_validation() -> None:
    validate_requirement_thresholds(
        reference_value=Decimal("14"),
        min_acceptable=Decimal("0"),
        max_acceptable=Decimal("15"),
        warning_threshold=Decimal("14.5"),
        rejection_threshold=Decimal("20"),
    )
    with pytest.raises(QualitySpecificationInvalidError):
        validate_requirement_thresholds(
            reference_value=None,
            min_acceptable=Decimal("16"),
            max_acceptable=Decimal("15"),
            warning_threshold=None,
            rejection_threshold=None,
        )
    with pytest.raises(QualitySpecificationInvalidError):
        validate_requirement_thresholds(
            reference_value=None,
            min_acceptable=None,
            max_acceptable=Decimal("15"),
            warning_threshold=None,
            rejection_threshold=Decimal("14"),
        )


# --- Scenario A: standard delivery -----------------------------------------


def test_scenario_a_reference_moisture_has_zero_deduction_line() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy)],
        observations={"moisture": _obs("14")},
    )
    assert result.physical_net_load == Decimal("10000")
    assert result.total_deduction == Decimal("0.000000000000")
    assert result.quality_adjusted_quantity == Decimal("10000.000000000000")
    assert result.recommendation == RECOMMENDATION_ACCEPTED
    assert len(result.deduction_lines) == 1
    assert result.deduction_lines[0].deduction_amount == 0


# --- Scenario B/C: direct vs dry matter ------------------------------------


def test_scenario_b_direct_percentage_point_deduction() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy)],
        observations={"moisture": _obs("18")},
    )
    assert result.total_deduction == Decimal("400.000000000000")
    assert result.quality_adjusted_quantity == Decimal("9600.000000000000")


def test_scenario_c_dry_matter_equivalent_differs_from_direct() -> None:
    policy = _policy(POLICY_DRY_MATTER, reference="14")
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy)],
        observations={"moisture": _obs("18")},
    )
    assert result.total_deduction == Decimal("465.116279069767")
    assert result.quality_adjusted_quantity == Decimal("9534.883720930233")
    assert result.deduction_lines[0].unrounded_amount == Decimal("465.116279069767441860465116")
    assert result.total_deduction != Decimal("400")


def test_dry_matter_below_reference_does_not_award_a_bonus() -> None:
    policy = _policy(POLICY_DRY_MATTER, reference="14")
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy)],
        observations={"moisture": _obs("10")},
    )
    assert result.total_deduction == Decimal("0.000000000000")
    assert result.quality_adjusted_quantity == Decimal("10000.000000000000")


# --- Scenario D: deduction composition -------------------------------------


def test_scenario_d_independent_and_sequential_composition() -> None:
    first = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        policy_id="p4",
        code="P4",
        parameter_id="four",
        basis=BASIS_ORIGINAL,
    )
    second_independent = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        policy_id="p2i",
        code="P2I",
        parameter_id="two",
        basis=BASIS_ORIGINAL,
    )
    second_sequential = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        policy_id="p2s",
        code="P2S",
        parameter_id="two",
        basis=BASIS_REMAINING,
    )
    req_one = _requirement(first, parameter_id="four", parameter_code="FOUR")
    req_two_ind = _requirement(
        second_independent,
        sequence=2,
        parameter_id="two",
        parameter_code="TWO",
    )
    req_two_seq = _requirement(
        second_sequential,
        sequence=2,
        parameter_id="two",
        parameter_code="TWO",
    )
    observations = {
        "four": _obs("4", parameter_id="four", code="FOUR"),
        "two": _obs("2", parameter_id="two", code="TWO"),
    }
    independent = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[req_one, req_two_ind],
        observations=observations,
    )
    sequential = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[req_one, req_two_seq],
        observations=observations,
    )
    assert independent.total_deduction == Decimal("600.000000000000")
    assert independent.quality_adjusted_quantity == Decimal("9400.000000000000")
    assert sequential.total_deduction == Decimal("592.000000000000")
    assert sequential.quality_adjusted_quantity == Decimal("9408.000000000000")


# --- Thresholds and recommendation -----------------------------------------


def test_threshold_boundaries_are_explicit() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    requirement = _requirement(
        policy,
        min_acceptable="10",
        max_acceptable="15",
        warning="14",
        rejection="20",
    )
    at_max = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("15")},
    )
    assert at_max.recommendation == RECOMMENDATION_ACCEPTED
    assert not any(w.startswith("conditional") for w in at_max.warnings)

    above_max = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("19.999999")},
    )
    assert above_max.recommendation == RECOMMENDATION_CONDITIONAL
    assert not above_max.mandatory_rejection

    at_rejection = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("20")},
    )
    assert at_rejection.recommendation != RECOMMENDATION_REJECTED
    above_rejection = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("20.000001")},
    )
    assert above_rejection.recommendation == RECOMMENDATION_REJECTED
    assert above_rejection.mandatory_rejection

    below_min = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("9.999999")},
    )
    assert below_min.mandatory_rejection
    assert below_min.recommendation == RECOMMENDATION_REJECTED


def test_warning_threshold_and_policy_affects_both() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14", affects=AFFECTS_BOTH)
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy, warning="13")],
        observations={"moisture": _obs("15")},
    )
    assert "warning:MOISTURE:warning_threshold" in result.warnings
    assert result.recommendation == RECOMMENDATION_REVIEW


# --- Missing observations ---------------------------------------------------


def test_missing_required_observation_is_never_treated_as_zero() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    with pytest.raises(MissingRequiredObservationError) as exc:
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[_requirement(policy)],
            observations={},
        )
    assert "MOISTURE" in str(exc.value)


def test_optional_parameter_without_policy_may_be_missing() -> None:
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(None, required=False)],
        observations={},
    )
    assert result.recommendation == RECOMMENDATION_ACCEPTED
    assert "optional:MOISTURE:missing" in result.warnings


# --- Invalid calculations (Scenario L) -------------------------------------


def test_invalid_observation_values_never_produce_an_evaluation() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    for value in ("-1", "101", "NaN", "Infinity", "18%"):
        with pytest.raises(InvalidPercentageError):
            evaluate_quality(
                physical_net_load=Decimal("10000"),
                requirements=[_requirement(policy)],
                observations={"moisture": _obs(value)},
            )


def test_deduction_exceeding_basis_and_negative_adjusted_quantity() -> None:
    fixed = _policy(POLICY_FIXED_MASS, parameter_id="bag", fixed_mass="10001")
    with pytest.raises(DeductionExceedsBasisError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[_requirement(fixed, parameter_id="bag", parameter_code="BAG")],
            observations={"bag": _obs("0", parameter_id="bag", code="BAG")},
        )

    first = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        policy_id="p60a",
        code="P60A",
        parameter_id="a",
        basis=BASIS_ORIGINAL,
    )
    second = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        policy_id="p60b",
        code="P60B",
        parameter_id="b",
        basis=BASIS_ORIGINAL,
    )
    with pytest.raises(NegativeAdjustedQuantityError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[
                _requirement(first, parameter_id="a", parameter_code="A"),
                _requirement(second, sequence=2, parameter_id="b", parameter_code="B"),
            ],
            observations={
                "a": _obs("60", parameter_id="a", code="A"),
                "b": _obs("60", parameter_id="b", code="B"),
            },
        )


def test_duplicate_policy_and_bad_basis_are_rejected() -> None:
    policy = _policy(POLICY_IMPURITY_PERCENTAGE, parameter_id="a")
    with pytest.raises(QualitySpecificationInvalidError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[
                _requirement(policy, parameter_id="a", parameter_code="A"),
                _requirement(policy, sequence=2, parameter_id="a", parameter_code="A"),
            ],
            observations={"a": _obs("1", parameter_id="a", code="A")},
        )
    bad_basis = _policy(
        POLICY_MOISTURE_DIRECT,
        reference="14",
        basis=BASIS_REMAINING,
    )
    with pytest.raises(UnsupportedCalculationStrategyError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[_requirement(bad_basis)],
            observations={"moisture": _obs("18")},
        )


# --- Packaging (Scenario P) -------------------------------------------------


def test_packaging_tare_deduction_and_missing_evidence() -> None:
    packaging = _policy(
        POLICY_PACKAGING_TARE,
        policy_id="pack",
        parameter_id=None,
        tare="0.05",
    )
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[],
        observations={},
        packaging_policy=packaging,
        packaging_quantity=200,
    )
    assert result.total_deduction == Decimal("10.000000000000")
    assert result.quality_adjusted_quantity == Decimal("9990.000000000000")
    assert result.physical_net_load == Decimal("10000")
    assert result.deduction_lines[0].rule_key == "packaging:pack"
    with pytest.raises(MissingRequiredObservationError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[],
            observations={},
            packaging_policy=packaging,
        )
    with pytest.raises(DuplicateDeductionError):
        evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[
                _requirement(
                    _policy(
                        POLICY_IMPURITY_PERCENTAGE,
                        policy_id="pack",
                        parameter_id="a",
                    ),
                    parameter_id="a",
                    parameter_code="A",
                )
            ],
            observations={"a": _obs("1", parameter_id="a", code="A")},
            packaging_policy=packaging,
            packaging_quantity=1,
        )


# --- Determinism, monotonicity and historical stability ---------------------


def test_identical_inputs_produce_identical_outputs() -> None:
    policy = _policy(POLICY_DRY_MATTER, reference="14")
    requirement = _requirement(policy)
    first = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("18")},
    )
    second = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[requirement],
        observations={"moisture": _obs("18")},
    )
    assert first == second


def test_deterministic_property_invariants() -> None:
    rng = random.Random(20261222)  # noqa: S311 - deterministic property test
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    requirement = _requirement(policy, max_acceptable="30", rejection="40")
    for _ in range(100):
        net = Decimal(rng.randint(1, 1_000_000)) / Decimal("100")
        moisture = Decimal(rng.randint(0, 3000)) / Decimal("100")
        result = evaluate_quality(
            physical_net_load=net,
            requirements=[requirement],
            observations={"moisture": _obs(str(moisture))},
        )
        assert result.total_deduction >= 0
        assert result.total_deduction <= net
        assert result.quality_adjusted_quantity >= 0
        assert result.quality_adjusted_quantity == net - result.total_deduction
        if moisture <= Decimal("14"):
            assert result.total_deduction == 0
        again = evaluate_quality(
            physical_net_load=net,
            requirements=[requirement],
            observations={"moisture": _obs(str(moisture))},
        )
        assert again == result


def test_adverse_moisture_is_monotonic_under_direct_policy() -> None:
    policy = _policy(POLICY_MOISTURE_DIRECT, reference="14")
    requirement = _requirement(policy, rejection="40")
    previous = Decimal("-1")
    for value in ("14", "15", "16", "18", "25"):
        result = evaluate_quality(
            physical_net_load=Decimal("10000"),
            requirements=[requirement],
            observations={"moisture": _obs(value)},
        )
        assert result.total_deduction >= previous
        previous = result.total_deduction


# --- Lifecycle transitions --------------------------------------------------


def test_document_and_inspection_transitions() -> None:
    assert_document_transition(DOCUMENT_STATUS_DRAFT, DOCUMENT_STATUS_APPROVED)
    assert_document_transition(DOCUMENT_STATUS_DRAFT, DOCUMENT_STATUS_RETIRED)
    assert_document_transition(DOCUMENT_STATUS_APPROVED, DOCUMENT_STATUS_ACTIVE)
    assert_document_transition(DOCUMENT_STATUS_ACTIVE, DOCUMENT_STATUS_RETIRED)
    with pytest.raises(InvalidTransitionError):
        assert_document_transition(DOCUMENT_STATUS_RETIRED, DOCUMENT_STATUS_ACTIVE)
    assert_inspection_transition(INSPECTION_STATUS_SAMPLING, INSPECTION_STATUS_READY)
    assert_inspection_transition(INSPECTION_STATUS_READY, INSPECTION_STATUS_EVALUATED)
    with pytest.raises(InvalidTransitionError):
        assert_inspection_transition(INSPECTION_STATUS_READY, INSPECTION_STATUS_PENDING_REVIEW)
    assert_inspection_transition(INSPECTION_STATUS_EVALUATED, INSPECTION_STATUS_PENDING_REVIEW)
    assert_inspection_transition(INSPECTION_STATUS_EVALUATED, INSPECTION_STATUS_FINALIZED)
    assert_inspection_transition(INSPECTION_STATUS_FINALIZED, INSPECTION_STATUS_SUPERSEDED)
    assert_inspection_transition(INSPECTION_STATUS_FINALIZED, INSPECTION_STATUS_VOIDED)
    with pytest.raises(InvalidTransitionError):
        assert_inspection_transition(INSPECTION_STATUS_VOIDED, INSPECTION_STATUS_READY)
    with pytest.raises(InvalidTransitionError):
        assert_inspection_transition(INSPECTION_STATUS_SUPERSEDED, INSPECTION_STATUS_FINALIZED)


# --- Zero-deduction acceptance (Scenario R) ---------------------------------


def test_zero_deduction_evaluation_is_retained() -> None:
    policy = _policy(POLICY_NO_DEDUCTION)
    result = evaluate_quality(
        physical_net_load=Decimal("10000"),
        requirements=[_requirement(policy)],
        observations={"moisture": _obs("12")},
    )
    assert result.total_deduction == 0
    assert result.quality_adjusted_quantity == Decimal("10000.000000000000")
    assert len(result.deduction_lines) == 1
    assert result.recommendation == RECOMMENDATION_ACCEPTED


def test_policy_rounding_scale_uses_half_even_at_line_stage() -> None:
    policy_down = _policy(
        POLICY_IMPURITY_PERCENTAGE,
        parameter_id="imp",
        rounding_scale=2,
    )
    requirement = _requirement(policy_down, parameter_id="imp", parameter_code="IMP")
    down = evaluate_quality(
        physical_net_load=Decimal("12.5"),
        requirements=[requirement],
        observations={"imp": _obs("1", parameter_id="imp", code="IMP")},
    )
    # 12.5 * 1 / 100 = 0.125 -> half-even to 2 decimals = 0.12.
    assert down.deduction_lines[0].unrounded_amount == Decimal("0.125")
    assert down.total_deduction == Decimal("0.12")
    assert down.quality_adjusted_quantity == Decimal("12.38")
    up = evaluate_quality(
        physical_net_load=Decimal("13.5"),
        requirements=[requirement],
        observations={"imp": _obs("1", parameter_id="imp", code="IMP")},
    )
    # 13.5 * 1 / 100 = 0.135 -> half-even to 2 decimals = 0.14.
    assert up.total_deduction == Decimal("0.14")
    assert up.quality_adjusted_quantity == Decimal("13.36")
