# P2.1 contact validation. No database.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.errors import ContactInvalidError
from pyrb.modules.mdm.application.rules import (
    CONTACT_PURPOSES,
    normalize_email,
    normalize_phone,
    require_contact_purpose,
    validate_contact_channels,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+92 (300) 123-4567", "+923001234567"),
        (" 0300 1234567 ", "03001234567"),
        ("+1.555.123.4567", "+15551234567"),
    ],
)
def test_phone_normalization(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "bad", ["abc123", "12345", "+1234567890123456", "++923001234567", "", None, 92]
)
def test_phone_rejection(bad: object) -> None:
    with pytest.raises(ContactInvalidError):
        normalize_phone(bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Ali@Example.COM ", "ali@example.com"), ("a.b@x.co.uk", "a.b@x.co.uk")],
)
def test_email_normalization(raw: str, expected: str) -> None:
    assert normalize_email(raw) == expected


@pytest.mark.parametrize(
    "bad", ["no-at", "a@b", "a b@c.com", "@x.com", "a@x.", "a" * 250 + "@x.com", None]
)
def test_email_rejection(bad: object) -> None:
    with pytest.raises(ContactInvalidError):
        normalize_email(bad)


def test_channel_presence_required() -> None:
    validate_contact_channels("+923001234567", None)
    validate_contact_channels(None, "a@b.co")
    with pytest.raises(ContactInvalidError):
        validate_contact_channels(None, None)


def test_contact_purposes_are_controlled() -> None:
    assert (
        frozenset({"general", "billing", "sales", "procurement", "logistics"}) == CONTACT_PURPOSES
    )
    assert require_contact_purpose("general") == "general"
    with pytest.raises(ContactInvalidError):
        require_contact_purpose("emergency")
