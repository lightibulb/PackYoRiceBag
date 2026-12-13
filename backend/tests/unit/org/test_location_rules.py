# P2.4 pure location rules. No database, no ORM import.
from __future__ import annotations

import pytest

from pyrb.modules.org.application.errors import (
    LocationInvalidError,
    LocationLeafParentError,
)
from pyrb.modules.org.application.location_rules import (
    LEAF_LOCATION_TYPES,
    LOCATION_PURPOSES,
    LOCATION_TYPES,
    MAX_ANCESTORS,
    MAX_SUBTREE_NODES,
    normalize_code,
    normalize_name,
    require_location_purpose,
    require_location_type,
    require_parent_type_allowed,
    validate_floor_level,
)


def test_catalogues_are_controlled_and_frozen() -> None:
    assert (
        frozenset({"zone", "area", "section", "room", "rack", "shelf", "bin", "floor_location"})
        == LOCATION_TYPES
    )
    assert "other" not in LOCATION_TYPES
    assert (
        frozenset(
            {
                "storage",
                "receiving",
                "dispatch",
                "staging",
                "quality_hold",
                "production_feed",
                "production_output",
                "damaged_goods",
                "other",
            }
        )
        == LOCATION_PURPOSES
    )
    assert LEAF_LOCATION_TYPES <= LOCATION_TYPES
    assert frozenset({"bin", "floor_location"}) == LEAF_LOCATION_TYPES


def test_traversal_bounds_are_bounded() -> None:
    assert MAX_ANCESTORS == 7
    assert MAX_SUBTREE_NODES == 500


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(" wh01-z01 ", "WH01-Z01"), ("wh01.z01/r02-b05", "WH01.Z01/R02-B05")],
)
def test_code_normalization(raw: str, expected: str) -> None:
    assert normalize_code(raw) == expected


@pytest.mark.parametrize("bad", ["", "   ", "has space", "bin#1", "x" * 65, None, 7, "-lead"])
def test_code_rejection(bad: object) -> None:
    with pytest.raises(LocationInvalidError):
        normalize_code(bad)


def test_name_normalization() -> None:
    assert normalize_name("  Paddy   Zone  A ") == "Paddy Zone A"
    for bad in ("", "   ", None, 5, "x" * 256):
        with pytest.raises(LocationInvalidError):
            normalize_name(bad)


def test_type_and_purpose_rejection() -> None:
    assert require_location_type("rack") == "rack"
    assert require_location_purpose("quality_hold") == "quality_hold"
    for bad in ("other", "RACK", "", None):
        with pytest.raises(LocationInvalidError):
            require_location_type(bad)
    for bad in ("quarantine", "STORAGE", "", None):
        with pytest.raises(LocationInvalidError):
            require_location_purpose(bad)


def test_leaf_types_cannot_be_parents() -> None:
    require_parent_type_allowed("rack")
    for leaf in ("bin", "floor_location"):
        with pytest.raises(LocationLeafParentError):
            require_parent_type_allowed(leaf)


def test_floor_level_validation_rejects_bool_before_int() -> None:
    assert validate_floor_level(None) is None
    assert validate_floor_level(0) == 0
    assert validate_floor_level(-20) == -20
    assert validate_floor_level(200) == 200
    # bool subclasses int: it must be rejected, not silently become 1.
    with pytest.raises(LocationInvalidError):
        validate_floor_level(True)
    for bad in (-21, 201, "3", 1.5):
        with pytest.raises(LocationInvalidError):
            validate_floor_level(bad)
