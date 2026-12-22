"""Pure P3.2 gate-entry and weighbridge rules. No ORM, no HTTP, no infrastructure.

Precision model (P0.3 D4 / P2.3):
- input weights: finite positive decimals, scale <= 3, |w| < 10^12
- original weight stored NUMERIC(18,3) in its recorded unit
- unit factor snapshot NUMERIC(24,12) copied at measurement time
- canonical mass weight: Decimal context 28, one final quantize to scale 12
  ROUND_HALF_EVEN, expressed in the mass canonical unit (KG)
- ticket net load = loaded canonical - empty canonical (exact at scale 12)
- floats and booleans are rejected outright; no hardcoded maund factor

State machines:
- gate entry: registered -> weighing -> weighment_completed -> departed;
  registered -> departed/cancelled; weighing -> departed; controlled void of a
  finalized ticket moves weighment_completed -> weighing for replacement.
- ticket: open -> first_weighment_recorded -> ready_for_finalization ->
  finalized; any non-voided state -> voided. Reweigh is pre-finalization only.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any, Final

from pyrb.modules.procurement.domain.errors import (
    InvalidMeasurementPairError,
    InvalidTransitionError,
    InvalidVehicleError,
    ProcurementInvalidError,
    ProcurementReferenceInvalidError,
    WeightInvalidError,
)

GATE_ENTRY_STATUS_REGISTERED: Final = "registered"
GATE_ENTRY_STATUS_WEIGHING: Final = "weighing"
GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED: Final = "weighment_completed"
GATE_ENTRY_STATUS_DEPARTED: Final = "departed"
GATE_ENTRY_STATUS_CANCELLED: Final = "cancelled"
GATE_ENTRY_STATUSES: Final = frozenset(
    {
        GATE_ENTRY_STATUS_REGISTERED,
        GATE_ENTRY_STATUS_WEIGHING,
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
        GATE_ENTRY_STATUS_DEPARTED,
        GATE_ENTRY_STATUS_CANCELLED,
    }
)
GATE_ENTRY_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    GATE_ENTRY_STATUS_REGISTERED: frozenset(
        {
            GATE_ENTRY_STATUS_WEIGHING,
            GATE_ENTRY_STATUS_DEPARTED,
            GATE_ENTRY_STATUS_CANCELLED,
        }
    ),
    GATE_ENTRY_STATUS_WEIGHING: frozenset(
        {GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED, GATE_ENTRY_STATUS_DEPARTED}
    ),
    GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED: frozenset(
        {GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_WEIGHING}
    ),
    GATE_ENTRY_STATUS_DEPARTED: frozenset(),
    GATE_ENTRY_STATUS_CANCELLED: frozenset(),
}
ACTIVE_GATE_ENTRY_STATUSES: Final = frozenset(
    {
        GATE_ENTRY_STATUS_REGISTERED,
        GATE_ENTRY_STATUS_WEIGHING,
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
    }
)

TICKET_STATUS_OPEN: Final = "open"
TICKET_STATUS_FIRST_WEIGHMENT: Final = "first_weighment_recorded"
TICKET_STATUS_READY: Final = "ready_for_finalization"
TICKET_STATUS_FINALIZED: Final = "finalized"
TICKET_STATUS_VOIDED: Final = "voided"
TICKET_STATUSES: Final = frozenset(
    {
        TICKET_STATUS_OPEN,
        TICKET_STATUS_FIRST_WEIGHMENT,
        TICKET_STATUS_READY,
        TICKET_STATUS_FINALIZED,
        TICKET_STATUS_VOIDED,
    }
)
TICKET_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    TICKET_STATUS_OPEN: frozenset({TICKET_STATUS_FIRST_WEIGHMENT, TICKET_STATUS_VOIDED}),
    TICKET_STATUS_FIRST_WEIGHMENT: frozenset({TICKET_STATUS_READY, TICKET_STATUS_VOIDED}),
    TICKET_STATUS_READY: frozenset({TICKET_STATUS_FINALIZED, TICKET_STATUS_VOIDED}),
    TICKET_STATUS_FINALIZED: frozenset({TICKET_STATUS_VOIDED}),
    TICKET_STATUS_VOIDED: frozenset(),
}

MEASUREMENT_ROLE_LOADED: Final = "loaded"
MEASUREMENT_ROLE_EMPTY: Final = "empty"
MEASUREMENT_ROLES: Final = frozenset({MEASUREMENT_ROLE_LOADED, MEASUREMENT_ROLE_EMPTY})
REQUIRED_MEASUREMENT_ROLES: Final = MEASUREMENT_ROLES

ENTRY_SOURCE_MANUAL: Final = "manual"
ENTRY_SOURCES: Final = frozenset({ENTRY_SOURCE_MANUAL})
MASS_DIMENSION: Final = "mass"
MASS_CANONICAL_UNIT_CODE: Final = "KG"

CALC_PRECISION: Final = 28
WEIGHT_INPUT_SCALE: Final = 3
CANONICAL_WEIGHT_SCALE: Final = 12
_ROUNDING_MODE: Final = "half_even"
_MAX_WEIGHT: Final = Decimal("1000000000000")
_MAX_FACTOR: Final = Decimal("1000000000000")
_WEIGHT_QUANTUM: Final = Decimal("0.001")
_CANONICAL_QUANTUM: Final = Decimal("0.000000000001")
_STATION_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,31}$")
_VEHICLE_ALLOWED = re.compile(r"^[A-Za-z0-9 ./\\-]+$")


def normalize_station_code(value: Any) -> str:
    if not isinstance(value, str):
        raise ProcurementInvalidError("Station code must be a string.")
    cleaned = value.strip().upper()
    if not cleaned or not _STATION_CODE.match(cleaned):
        raise ProcurementInvalidError(
            "Station code must be 1-32 characters of A-Z, 0-9, '.', '_', '/' or '-'."
        )
    return cleaned


def normalize_vehicle_registration(
    value: Any, *, field: str = "vehicle_registration"
) -> tuple[str, str]:
    """Return (display, normalized). Preserve displayed text; compare alnum uppercase."""
    if not isinstance(value, str):
        raise InvalidVehicleError(f"{field} must be a string.")
    display = " ".join(value.split())
    if not display or len(display) > 32 or not _VEHICLE_ALLOWED.match(display):
        raise InvalidVehicleError()
    normalized = "".join(ch for ch in display.upper() if ch.isalnum())
    if not (2 <= len(normalized) <= 24):
        raise InvalidVehicleError()
    if not any(ch.isalnum() for ch in display):
        raise InvalidVehicleError()
    return display, normalized


def normalize_optional_vehicle_registration(
    value: Any, *, field: str = "trailer_registration"
) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    return normalize_vehicle_registration(value, field=field)


def validate_measurement_role(value: Any) -> str:
    if value not in MEASUREMENT_ROLES:
        raise ProcurementInvalidError("measurement_role must be 'loaded' or 'empty'.")
    return str(value)


def validate_weight(raw: Any, *, field: str = "weight_value") -> Decimal:
    if isinstance(raw, bool):
        raise WeightInvalidError(f"{field} must not be a boolean.")
    if isinstance(raw, float):
        raise WeightInvalidError(f"{field} must be a decimal string or integer.")
    try:
        if isinstance(raw, int):
            value = Decimal(raw)
        elif isinstance(raw, Decimal):
            value = raw
        elif isinstance(raw, str):
            value = Decimal(raw.strip())
        else:
            raise WeightInvalidError(f"{field} must be a decimal string or integer.")
    except InvalidOperation as exc:
        raise WeightInvalidError(f"{field} is not a valid decimal.") from exc
    if not value.is_finite():
        raise WeightInvalidError(f"{field} must be finite.")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -WEIGHT_INPUT_SCALE:
        raise WeightInvalidError(f"{field} exceeds {WEIGHT_INPUT_SCALE} decimal places.")
    if value <= 0:
        raise WeightInvalidError(f"{field} must be strictly positive.")
    if abs(value) >= _MAX_WEIGHT:
        raise WeightInvalidError(f"{field} exceeds the supported numeric envelope.")
    return value


def weight_for_db(value: Decimal) -> Decimal:
    return value.quantize(_WEIGHT_QUANTUM, rounding=ROUND_HALF_EVEN)


def canonical_weight(weight: Decimal, factor_to_canonical: Decimal) -> Decimal:
    """Convert original mass weight to canonical KG using the snapshotted factor."""
    if weight <= 0:
        raise WeightInvalidError("Weight must be strictly positive.")
    if factor_to_canonical <= 0 or factor_to_canonical >= _MAX_FACTOR:
        raise WeightInvalidError("Unit conversion factor is outside the supported envelope.")
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        exact = weight * factor_to_canonical
        if exact <= 0:
            raise WeightInvalidError("Canonical weight must be strictly positive.")
        if exact >= _MAX_WEIGHT:
            raise WeightInvalidError("Canonical weight exceeds the supported envelope.")
        try:
            result = exact.quantize(_CANONICAL_QUANTUM, rounding=ROUND_HALF_EVEN)
        except InvalidOperation as exc:
            raise WeightInvalidError("Canonical weight cannot be represented.") from exc
    if result <= 0:
        raise WeightInvalidError("Canonical weight underflows the supported scale.")
    return result


def compute_net_load(loaded_canonical: Decimal, empty_canonical: Decimal) -> Decimal:
    if loaded_canonical <= 0 or empty_canonical <= 0:
        raise InvalidMeasurementPairError()
    if loaded_canonical <= empty_canonical:
        raise InvalidMeasurementPairError()
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        net = loaded_canonical - empty_canonical
    if net <= 0 or net >= _MAX_WEIGHT:
        raise InvalidMeasurementPairError()
    return net


def ticket_status_for_active_roles(active_roles: set[str] | frozenset[str]) -> str:
    unknown = set(active_roles) - MEASUREMENT_ROLES
    if unknown:
        raise ProcurementInvalidError("Unknown measurement role.")
    if len(active_roles) == 2:
        return TICKET_STATUS_READY
    if len(active_roles) == 1:
        return TICKET_STATUS_FIRST_WEIGHMENT
    return TICKET_STATUS_OPEN


def assert_transition(current: str, target: str, transitions: dict[str, frozenset[str]]) -> None:
    if target not in transitions.get(current, frozenset()):
        raise InvalidTransitionError()


def assert_ticket_voidable(status: str) -> None:
    if status == TICKET_STATUS_VOIDED:
        raise InvalidTransitionError()
    if status not in TICKET_STATUSES:
        raise InvalidTransitionError()


def resolve_supplier_reference(
    explicit_supplier_id: Any,
    contract_supplier_id: Any,
    purchase_order_supplier_id: Any,
) -> Any:
    """All supplied supplier references must agree; omitted supplier derives from commitment."""
    values = [
        value
        for value in (explicit_supplier_id, contract_supplier_id, purchase_order_supplier_id)
        if value is not None
    ]
    if len(set(values)) > 1:
        raise ProcurementReferenceInvalidError("Supplier references do not match.")
    return values[0] if values else None


def assert_contract_po_consistency(contract_id: Any, po_contract_id: Any) -> None:
    if contract_id is not None and po_contract_id is not None and contract_id != po_contract_id:
        raise ProcurementReferenceInvalidError(
            "The purchase order does not belong to the referenced contract."
        )


def assert_product_reference(
    product_id: Any,
    product_variant_id: Any,
    expected_product_id: Any,
    expected_variant_id: Any | None,
) -> None:
    if (
        expected_product_id is not None
        and product_id is not None
        and expected_product_id != product_id
    ):
        raise ProcurementReferenceInvalidError("Expected product does not match the reference.")
    if (
        expected_variant_id is not None
        and product_variant_id is not None
        and expected_variant_id != product_variant_id
    ):
        raise ProcurementReferenceInvalidError("Expected product variant does not match.")
