"""P3.2 pure weighbridge rules. No database, no HTTP, no optional drivers."""

from __future__ import annotations

from decimal import Decimal

import pytest

from pyrb.modules.procurement.domain.errors import (
    InvalidMeasurementPairError,
    InvalidTransitionError,
    InvalidVehicleError,
    ProcurementInvalidError,
    WeightInvalidError,
)
from pyrb.modules.procurement.domain.weighbridge_rules import (
    GATE_ENTRY_STATUS_CANCELLED,
    GATE_ENTRY_STATUS_DEPARTED,
    GATE_ENTRY_STATUS_REGISTERED,
    GATE_ENTRY_STATUS_WEIGHING,
    GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
    GATE_ENTRY_TRANSITIONS,
    MASS_CANONICAL_UNIT_CODE,
    MEASUREMENT_ROLE_EMPTY,
    MEASUREMENT_ROLE_LOADED,
    TICKET_STATUS_FINALIZED,
    TICKET_STATUS_FIRST_WEIGHMENT,
    TICKET_STATUS_OPEN,
    TICKET_STATUS_READY,
    TICKET_STATUS_VOIDED,
    TICKET_TRANSITIONS,
    assert_transition,
    canonical_weight,
    compute_net_load,
    normalize_optional_vehicle_registration,
    normalize_station_code,
    normalize_vehicle_registration,
    ticket_status_for_active_roles,
    validate_weight,
)

KG = Decimal("1")
TONNE = Decimal("1000")


def test_normalize_station_code() -> None:
    assert normalize_station_code("wb-1") == "WB-1"
    assert normalize_station_code("  a.b/c_d-9 ") == "A.B/C_D-9"
    for bad in ("", "   ", "WB@1", "a" * 33):
        with pytest.raises(ProcurementInvalidError):
            normalize_station_code(bad)
    with pytest.raises(ProcurementInvalidError):
        normalize_station_code(123)  # type: ignore[arg-type]


def test_normalize_vehicle_registration() -> None:
    display, normalized = normalize_vehicle_registration("LA-1234")
    assert display == "LA-1234"
    assert normalized == "LA1234"
    display, normalized = normalize_vehicle_registration("  la 1234  ")
    assert display == "la 1234"
    assert normalized == "LA1234"
    # Not one rigid provincial format: punctuation/other scripts are preserved
    # in the displayed value while comparison uses alphanumerics only.
    display, normalized = normalize_vehicle_registration("AP-123(M)")
    assert display == "AP-123(M)"
    assert normalized == "AP123M"
    for bad in ("", "   ", "A", "!@#", "a" * 40, "AB" * 20):
        with pytest.raises(InvalidVehicleError):
            normalize_vehicle_registration(bad)
    assert normalize_optional_vehicle_registration(None) == (None, None)
    display, normalized = normalize_optional_vehicle_registration("TR-9")
    assert normalized == "TR9"


def test_validate_weight_rejects_floats_bools_nonfinite_and_scale() -> None:
    assert validate_weight("18000") == Decimal("18000")
    assert validate_weight("10.5") == Decimal("10.5")
    assert validate_weight(7) == Decimal("7")
    for bad in (True, False, 1.5, "NaN", "Infinity", "0", "-5", "10.1234", "1" * 13):
        with pytest.raises(WeightInvalidError):
            validate_weight(bad)


def test_canonical_weight_and_net() -> None:
    loaded = canonical_weight(Decimal("18000"), KG)
    empty = canonical_weight(Decimal("8000"), KG)
    assert loaded == Decimal("18000.000000000000")
    assert empty == Decimal("8000.000000000000")
    assert compute_net_load(loaded, empty) == Decimal("10000.000000000000")

    # tonne factor
    loaded_t = canonical_weight(Decimal("18"), TONNE)
    empty_t = canonical_weight(Decimal("8"), TONNE)
    assert compute_net_load(loaded_t, empty_t) == Decimal("10000.000000000000")

    with pytest.raises(WeightInvalidError):
        canonical_weight(Decimal("1000000"), KG)
    assert canonical_weight(Decimal("999999.999999999999"), KG) == Decimal("999999.999999999999")
    with pytest.raises(InvalidMeasurementPairError):
        compute_net_load(Decimal("1000001"), Decimal("1"))
    with pytest.raises(InvalidMeasurementPairError):
        compute_net_load(Decimal("7000"), Decimal("8000"))
    with pytest.raises(InvalidMeasurementPairError):
        compute_net_load(Decimal("8000"), Decimal("8000"))


def test_historical_conversion_stability() -> None:
    # A factor snapshotted today yields the same canonical weight even if the
    # unit configuration changes tomorrow.
    factor_a = Decimal("1")
    factor_b = Decimal("0.90718474")  # hypothetical reconfiguration
    w1 = canonical_weight(Decimal("18000"), factor_a)
    w2 = canonical_weight(Decimal("18000"), factor_b)
    assert w1 != w2
    assert w1 == Decimal("18000.000000000000")


def test_ticket_status_for_active_roles() -> None:
    assert ticket_status_for_active_roles(set()) == TICKET_STATUS_OPEN
    assert (
        ticket_status_for_active_roles({MEASUREMENT_ROLE_LOADED}) == TICKET_STATUS_FIRST_WEIGHMENT
    )
    assert ticket_status_for_active_roles({MEASUREMENT_ROLE_EMPTY}) == TICKET_STATUS_FIRST_WEIGHMENT
    assert (
        ticket_status_for_active_roles({MEASUREMENT_ROLE_LOADED, MEASUREMENT_ROLE_EMPTY})
        == TICKET_STATUS_READY
    )
    with pytest.raises(ProcurementInvalidError):
        ticket_status_for_active_roles({"bogus"})


def test_gate_entry_transitions() -> None:
    assert_transition(
        GATE_ENTRY_STATUS_REGISTERED, GATE_ENTRY_STATUS_WEIGHING, GATE_ENTRY_TRANSITIONS
    )
    assert_transition(
        GATE_ENTRY_STATUS_WEIGHING, GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED, GATE_ENTRY_TRANSITIONS
    )
    assert_transition(
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED, GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_TRANSITIONS
    )
    assert_transition(
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED, GATE_ENTRY_STATUS_WEIGHING, GATE_ENTRY_TRANSITIONS
    )
    with pytest.raises(InvalidTransitionError):
        assert_transition(
            GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_WEIGHING, GATE_ENTRY_TRANSITIONS
        )
    with pytest.raises(InvalidTransitionError):
        assert_transition(
            GATE_ENTRY_STATUS_CANCELLED, GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_TRANSITIONS
        )


def test_ticket_transitions() -> None:
    assert_transition(TICKET_STATUS_OPEN, TICKET_STATUS_FIRST_WEIGHMENT, TICKET_TRANSITIONS)
    assert_transition(TICKET_STATUS_FIRST_WEIGHMENT, TICKET_STATUS_READY, TICKET_TRANSITIONS)
    assert_transition(TICKET_STATUS_READY, TICKET_STATUS_FINALIZED, TICKET_TRANSITIONS)
    assert_transition(TICKET_STATUS_OPEN, TICKET_STATUS_VOIDED, TICKET_TRANSITIONS)
    assert_transition(TICKET_STATUS_FINALIZED, TICKET_STATUS_VOIDED, TICKET_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(TICKET_STATUS_VOIDED, TICKET_STATUS_FINALIZED, TICKET_TRANSITIONS)
    with pytest.raises(InvalidTransitionError):
        assert_transition(TICKET_STATUS_FINALIZED, TICKET_STATUS_READY, TICKET_TRANSITIONS)


def test_mass_canonical_unit_code() -> None:
    assert MASS_CANONICAL_UNIT_CODE == "KG"


def test_measurement_role_constants() -> None:
    assert MEASUREMENT_ROLE_LOADED == "loaded"
    assert MEASUREMENT_ROLE_EMPTY == "empty"
