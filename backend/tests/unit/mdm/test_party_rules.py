# P2.1 pure party rules. No database, no ORM import.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.errors import PartyInvalidError, RoleInvalidError
from pyrb.modules.mdm.application.rules import (
    PARTY_TYPES,
    ROLE_CODES,
    normalize_optional_text,
    normalize_required_text,
    normalized_name_key,
    require_role_code,
    validate_party_type,
    validate_registration_for_type,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Ali   Traders ", "Ali Traders"), ("\tAl\n  Rice\tMill ", "Al Rice Mill")],
)
def test_required_text_trims_and_collapses(raw: str, expected: str) -> None:
    assert normalize_required_text(raw, field="display_name", max_length=255) == expected


@pytest.mark.parametrize("bad", ["", "   ", "\t\n", None, 42, "x" * 256])
def test_required_text_rejects_bad_values(bad: object) -> None:
    with pytest.raises(PartyInvalidError):
        normalize_required_text(bad, field="display_name", max_length=255)


@pytest.mark.parametrize("cleared", [None, "", "   "])
def test_optional_text_whitespace_clears(cleared: object) -> None:
    assert normalize_optional_text(cleared, field="legal_name", max_length=255) is None


def test_optional_text_normalizes_and_caps() -> None:
    assert normalize_optional_text("  a  b ", field="legal_name", max_length=255) == "a b"
    with pytest.raises(PartyInvalidError):
        normalize_optional_text("x" * 65, field="external_ref", max_length=64)


def test_name_key_is_casefolded_display_case_preserved() -> None:
    assert normalized_name_key("ALI Traders") == "ali traders"


def test_party_types_supported() -> None:
    assert frozenset({"individual", "organization"}) == PARTY_TYPES
    assert validate_party_type("individual") == "individual"
    with pytest.raises(PartyInvalidError):
        validate_party_type("company")


def test_registration_only_for_organizations() -> None:
    validate_registration_for_type("organization", "REG-1")
    validate_registration_for_type("individual", None)
    with pytest.raises(PartyInvalidError):
        validate_registration_for_type("individual", "CNIC-ISH")


def test_role_catalogue_is_frozen_and_controlled() -> None:
    assert (
        frozenset({"customer", "supplier", "farmer", "broker", "transporter", "service_provider"})
        == ROLE_CODES
    )
    assert "other" not in ROLE_CODES
    for code in ROLE_CODES:
        assert require_role_code(code) == code
    for bad in ("other", "CUSTOMER", "arthi", "", None):
        with pytest.raises(RoleInvalidError):
            require_role_code(bad)
