# Batch F3. Pure validators, no database.
from __future__ import annotations

import pytest

from pyrb.modules.config.application.validators import (
    ConfigInvalidValueError,
    validate_locale,
    validate_timezone,
)


@pytest.mark.parametrize("zone", ["UTC", "Asia/Karachi", "America/New_York", "Etc/UTC"])
def test_real_iana_zones_are_accepted(zone: str) -> None:
    assert validate_timezone(zone) == zone


@pytest.mark.parametrize("bad", ["Not/AZone", "Mars/Olympus", "", "utc", 42, None])
def test_invalid_timezones_are_rejected(bad: object) -> None:
    with pytest.raises(ConfigInvalidValueError):
        validate_timezone(bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("en", "en"),
        ("en-pk", "en-PK"),
        ("EN-gb", "en-GB"),
        ("ur-PK", "ur-PK"),
        ("zh-hant-tw", "zh-Hant-TW"),
        ("en_US", "en-US"),
        ("de-DE-1901", "de-DE-1901"),
        ("en-US-u-ca-gregory", "en-US-u-ca-gregory"),
    ],
)
def test_well_formed_locales_normalize(raw: str, expected: str) -> None:
    assert validate_locale(raw) == expected


@pytest.mark.parametrize(
    "bad", ["", "e", "toolonglanguage", "en-", "en-USA", "en-1", "x-private", 7, None]
)
def test_malformed_locales_are_rejected(bad: object) -> None:
    with pytest.raises(ConfigInvalidValueError):
        validate_locale(bad)


def test_registry_membership_is_not_claimed() -> None:
    """Documented limitation: well-formed but unregistered subtags pass."""
    assert validate_locale("zz-ZZ") == "zz-ZZ"
