# P2.1 address validation. No database.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.errors import AddressInvalidError
from pyrb.modules.mdm.application.rules import (
    ADDRESS_PURPOSES,
    normalize_country_code,
    normalize_required_text,
    require_address_purpose,
)


@pytest.mark.parametrize(("raw", "expected"), [("pk", "PK"), (" us ", "US"), ("Gb", "GB")])
def test_country_format_normalization(raw: str, expected: str) -> None:
    assert normalize_country_code(raw) == expected


@pytest.mark.parametrize("bad", ["PAK", "1X", "", "P", None, 92])
def test_country_format_rejection(bad: object) -> None:
    with pytest.raises(AddressInvalidError):
        normalize_country_code(bad)


def test_country_registry_membership_is_not_claimed() -> None:
    # Documented limitation: format-valid but unregistered codes pass.
    assert normalize_country_code("zz") == "ZZ"


def test_address_line1_required_and_address_errors_are_coded() -> None:
    assert (
        normalize_required_text(
            "  12  Mill Road ",
            field="address_line1",
            max_length=255,
            error=AddressInvalidError,
        )
        == "12 Mill Road"
    )
    with pytest.raises(AddressInvalidError):
        normalize_required_text(
            "   ", field="address_line1", max_length=255, error=AddressInvalidError
        )


def test_address_purposes_are_controlled() -> None:
    assert frozenset({"registered", "residential", "mailing", "delivery"}) == ADDRESS_PURPOSES
    assert require_address_purpose("delivery") == "delivery"
    with pytest.raises(AddressInvalidError):
        require_address_purpose("warehouse")
