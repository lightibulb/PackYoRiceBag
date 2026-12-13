# P2.3 mathematical verification. Exact anchors + deterministic property grids.
#
# Maund fixture: 37.32417216 kg is the EXACT historical commercial derivation
# (576/7 lb x 0.45359237 kg/lb). It is an EXPLICIT policy fixture here, never a
# system constant (P0.4 D8; P23-02).
#
# Tolerance derivation (documented, not "approx"): each conversion quantizes
# once at scale 12, error <= 0.5e-12 absolute. Round trip amplifies the first
# error by F_b/F_a; composition by F_b/F_c. The grid clamps factors to
# [0.001, 1000], so the ratio bound is 1e6 and total drift <= 0.5e-6 + 1e-12.
# TOL = 1e-6 is therefore a PROVEN bound for the tested ranges, not a fudge.
from __future__ import annotations

import random
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

import pytest

from pyrb.modules.mdm.application.uom_errors import (
    ConversionIncompatibleError,
    ConversionOverflowError,
    ConversionUnderflowError,
    FactorInvalidError,
    QuantityInvalidError,
)
from pyrb.modules.mdm.application.uom_rules import (
    convert,
    validate_factor,
    validate_quantity,
)

MAUND = Decimal("37.32417216")  # explicit policy fixture, see module docstring
KG = Decimal(1)
G = Decimal("0.001")
TONNE = Decimal(1000)
TOL = Decimal("0.000001")


def _c(q: str | Decimal, fs: Decimal, ft: Decimal) -> Decimal:
    return convert(Decimal(q), fs, ft).result


def test_exact_anchors_terminating() -> None:
    assert _c("1", KG, G) == Decimal("1000")
    assert _c("1", TONNE, KG) == Decimal("1000")
    assert _c("1", G, KG) == Decimal("0.001")
    assert _c("1", MAUND, KG) == Decimal("37.32417216")
    # 37.32417216 x 5 = 186.6208608; / 2 = 93.3104304 (hand-derived, P23-11).
    assert _c("2.5", MAUND, KG) == Decimal("93.3104304")
    assert _c("40", MAUND, KG) == Decimal("1492.9668864")
    assert _c("37.32417216", KG, MAUND) == Decimal("1")
    assert _c("1", Decimal("0.000001"), TONNE) == Decimal("0.000000001")


def test_exact_anchors_are_unrounded() -> None:
    for q, fs, ft in (
        ("1", KG, G),
        ("1", MAUND, KG),
        ("37.32417216", KG, MAUND),
        ("1", Decimal("0.000001"), TONNE),
    ):
        outcome = convert(Decimal(q), fs, ft)
        assert outcome.result_rounded is False, (q, fs, ft)


def test_non_terminating_is_flagged_rounded_and_policy_correct() -> None:
    outcome = convert(Decimal(1), KG, MAUND)
    assert outcome.result_rounded is True
    with localcontext() as ctx:
        ctx.prec = 50
        expected = (Decimal(1) / MAUND).quantize(
            Decimal("0.000000000001"), rounding=ROUND_HALF_EVEN
        )
    assert outcome.result == expected


def test_identity_is_exact_for_any_quantity() -> None:
    for q in ("0", "1", "123.456789012345", "-7.5"):
        outcome = convert(Decimal(q), MAUND, MAUND)
        assert outcome.result == Decimal(q)
        assert outcome.result_rounded is False


def test_underflow_rejects_silent_zero() -> None:
    with pytest.raises(ConversionUnderflowError):
        convert(Decimal("0.000000000001"), KG, TONNE)


def test_overflow_rejects_envelope_breach() -> None:
    # 999999999999 t -> mg needs a coefficient far wider than context 28.
    with pytest.raises(ConversionOverflowError):
        convert(Decimal("999999999999"), TONNE, Decimal("0.000001"))


def test_value_just_below_envelope_at_exact_scale_is_accepted() -> None:
    """P23-16: the largest representable value below the envelope has EXACTLY
    12 decimal places, so quantizing to scale 12 is a NO-OP and the value must
    be ACCEPTED. An earlier version of this suite wrongly expected it to
    overflow; the engine was right and the expectation was wrong."""
    q = Decimal("999999999999.999999999999")
    assert validate_quantity(q) == q
    outcome = convert(q, Decimal(1), Decimal(1))
    assert outcome.result == q
    assert outcome.result_rounded is False


def test_rounding_across_envelope_boundary_overflows() -> None:
    """Post-quantize guard: a value BELOW 10^12 that ROUNDS UP to exactly
    10^12 must be rejected.

    A genuine crossing needs more than 12 decimals in the intermediate:
        (10^6 - 10^-8) x (10^6 + 10^-8) = 10^12 - 10^-16
                                      = 999999999999.9999999999999999
    which is 28 significant digits and therefore exact at context 28.
    Both inputs have 8 decimals and are below 10^12, so they pass the public
    validators: this path is reachable through the API, not a precondition
    violation. Quantizing to 12 places carries up to 10^12.
    """
    q = Decimal("999999.99999999")
    fs = Decimal("1000000.00000001")
    assert validate_quantity(q) == q
    assert validate_factor(fs) == fs
    with pytest.raises(ConversionOverflowError):
        convert(q, fs, Decimal(1))


def test_intermediate_rounding_up_to_envelope_is_rejected() -> None:
    """Pre-quantize guard: (10^6 - 10^-12) x (10^6 + 10^-12) = 10^12 - 10^-24
    exactly, which needs 36 significant digits. At context 28 the product
    rounds to exactly 10^12 and is rejected before quantization. Conservative
    by design: the envelope edge is never silently accepted."""
    q = Decimal("999999.999999999999")
    fs = Decimal("1000000.000000000001")
    assert validate_quantity(q) == q
    assert validate_factor(fs) == fs
    with pytest.raises(ConversionOverflowError):
        convert(q, fs, Decimal(1))


def test_zero_converts_exactly() -> None:
    outcome = convert(Decimal(0), KG, MAUND)
    assert outcome.result == Decimal(0)
    assert outcome.result_rounded is False


def _grid(seed: int, n: int) -> list[tuple[Decimal, Decimal, Decimal, Decimal]]:
    """Clamped so max |result| = 1000 x 1000 / 0.001 = 1e9 < 1e12 envelope."""
    # S311 flags generators unsuitable for CRYPTOGRAPHY. This is a fixed-seed,
    # reproducible property grid (P0.4 D10 determinism); it never produces keys,
    # tokens or secrets. Suppressed at this single call site instead of adding
    # S311 to the global test ignores, so genuine misuse elsewhere still fails.
    rng = random.Random(seed)  # noqa: S311
    rows = []
    for _ in range(n):
        q = Decimal(rng.randint(1, 10**6)).scaleb(-3)
        fs = Decimal(rng.randint(1, 10**6)).scaleb(-3)
        ft = Decimal(rng.randint(1, 10**6)).scaleb(-3)
        fb = Decimal(rng.randint(1, 10**6)).scaleb(-3)
        rows.append((q, fs, ft, fb))
    return rows


def test_property_round_trip_within_derived_bound() -> None:
    for q, fs, ft, _fb in _grid(20261211, 150):
        there = convert(q, fs, ft).result
        back = convert(there, ft, fs).result
        assert abs(back - q) <= TOL, (q, fs, ft, back)


def test_property_composition_within_derived_bound() -> None:
    for q, fs, ft, fb in _grid(20261212, 150):
        direct = convert(q, fs, ft).result
        via = convert(convert(q, fs, fb).result, fb, ft).result
        assert abs(direct - via) <= TOL, (q, fs, fb, ft)


def test_property_positivity_and_determinism() -> None:
    for q, fs, ft, _fb in _grid(20261213, 100):
        a = convert(q, fs, ft)
        b = convert(q, fs, ft)
        assert a == b
        assert a.result > 0


def test_dimensional_rejection_is_service_level() -> None:
    # Pure convert() is dimension-blind by design; the SERVICE rejects mixed
    # dimensions before calling it (proved in the integration suite). This
    # pins the error class contract only.
    assert ConversionIncompatibleError.status_code == 422


def test_validators_reject_floats_and_bools() -> None:
    """Binary floats and booleans are rejected to prevent precision loss.
    bool must be rejected BEFORE int (isinstance(True, int) is True)."""
    with pytest.raises(FactorInvalidError):
        validate_factor(0.5)
    with pytest.raises(FactorInvalidError):
        validate_factor(True)
    with pytest.raises(QuantityInvalidError):
        validate_quantity(0.1)
    with pytest.raises(QuantityInvalidError):
        validate_quantity(False)


def test_integer_inputs_still_obey_the_envelope() -> None:
    """int must not bypass the finite/scale/envelope checks."""
    assert validate_quantity(3) == Decimal(3)
    with pytest.raises(QuantityInvalidError):
        validate_quantity(10**12)
    with pytest.raises(FactorInvalidError):
        validate_factor(0)
