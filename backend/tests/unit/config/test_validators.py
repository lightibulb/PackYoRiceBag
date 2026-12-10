# Batch F3 + P1R-2 P4. Pure validators, no database.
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
        # P1R-2 P4 regressions: the exact previously reported examples.
        ("zh-cmn-Hans-CN", "zh-cmn-Hans-CN"),
        ("zh-cmn", "zh-cmn"),
        ("sl-rozaj-biske-1994", "sl-rozaj-biske-1994"),
        ("de-DE-1901-fonipa", "de-DE-1901-fonipa"),
        ("en-US-u-ca-gregory-nu-latn", "en-US-u-ca-gregory-nu-latn"),
        ("en-US-x-twain", "en-US-x-twain"),
        ("es-419", "es-419"),
    ],
)
def test_well_formed_locales_normalize(raw: str, expected: str) -> None:
    assert validate_locale(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("i-klingon", "i-klingon"),
        ("I-KLINGON", "i-klingon"),
        ("en-GB-oed", "en-GB-oed"),
        ("EN-GB-OED", "en-GB-oed"),
        ("sgn-be-fr", "sgn-BE-FR"),
        ("zh-min-nan", "zh-min-nan"),
        ("no-bok", "no-bok"),
        ("cel-gaulish", "cel-gaulish"),
    ],
)
def test_grandfathered_tags_supported(raw: str, expected: str) -> None:
    assert validate_locale(raw) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "e",
        "toolonglanguage",
        "en-",
        "en-1",
        "x-private",
        7,
        None,
        # P1R-2 P4: duplicate singletons / variants, malformed structure.
        "en-a-bbb-a-ccc",
        "en-a-aaa-b-bbb-a-ccc",
        "de-DE-1901-1901",
        "de-DE-fonipa-FONIPA",
        "en-a",
        "en-x",
        "en--US",
        "en-US-",
        "en-a-b-c-d",
        "abcdefghi",
        "en-\u00e9",
    ],
)
def test_malformed_locales_are_rejected(bad: object) -> None:
    with pytest.raises(ConfigInvalidValueError):
        validate_locale(bad)


def test_registry_membership_is_not_claimed() -> None:
    """Documented limitation: well-formed but unregistered subtags pass."""
    assert validate_locale("zz-ZZ") == "zz-ZZ"


def test_wellformed_but_unregistered_extlang_accepted() -> None:
    """P1R-2 P4 CONTRACT CORRECTION: 'en-USA' is language+extlang, well-formed
    per RFC 5646 but unregistered. The old test asserted rejection under the
    INCOMPLETE grammar; the assertion is corrected, not weakened."""
    assert validate_locale("en-USA") == "en-usa"
