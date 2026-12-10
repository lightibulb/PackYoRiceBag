"""Typed value validators for configuration (P1R-2 P4).

Timezone: IANA database via zoneinfo (tzdata dependency).

Locale: COMPLETE RFC 5646 (BCP 47) well-formedness grammar: extlang,
grandfathered tags, duplicate-singleton and duplicate-variant rejection,
private-use extensions. ASCII-only subtags.

Explicitly distinguished concepts:
- SYNTAX (implemented): full RFC 5646 ABNF + uniqueness rules.
- REGISTRY VALIDITY (NOT implemented): "zz-ZZ" and "en-USA" are well-formed
  but unregistered; accepted. Pinned by test.
- CANONICALIZATION: case only (language/extlang lower, script Title, region
  UPPER, variants/extensions/private-use lower). Underscores normalized to
  hyphens (existing contract, preserved).
- APPLICATION SUPPORT: private-use-ONLY tags ("x-...") are refused by
  application policy although RFC 5646 permits them (existing contract,
  preserved and pinned by test).

Dependency evaluation (2026-12-10, web-verified): langtags rejected (GPLv3,
last release 2017); langcodes rejected (CLDR matching/normalization, not a
strict grammar validator; would alter persisted case semantics; cannot be
locked in this environment). No new dependency.
"""

from __future__ import annotations

import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pyrb.platform.errors import AppError


class ConfigInvalidValueError(AppError):
    status_code = 422
    code = "config.invalid_value"
    title = "Invalid Configuration Value"
    safe_detail = "The supplied value does not satisfy the key's type or validation rules."


_LANGUAGE = re.compile(r"^[A-Za-z]{2,8}$")
_EXTLANG = re.compile(r"^[A-Za-z]{3}$")
_SCRIPT = re.compile(r"^[A-Za-z]{4}$")
_REGION = re.compile(r"^(?:[A-Za-z]{2}|[0-9]{3})$")
_VARIANT = re.compile(r"^(?:[A-Za-z0-9]{5,8}|[0-9][A-Za-z0-9]{3})$")
_ALNUM = re.compile(r"^[A-Za-z0-9]+$")

# RFC 5646 section 2.2.8 grandfathered tags: lowercase key -> canonical case.
_GRANDFATHERED: dict[str, str] = {
    "en-gb-oed": "en-GB-oed",
    "i-ami": "i-ami",
    "i-bnn": "i-bnn",
    "i-default": "i-default",
    "i-enochian": "i-enochian",
    "i-hak": "i-hak",
    "i-klingon": "i-klingon",
    "i-lux": "i-lux",
    "i-mingo": "i-mingo",
    "i-navajo": "i-navajo",
    "i-pwn": "i-pwn",
    "i-tao": "i-tao",
    "i-tay": "i-tay",
    "i-tsu": "i-tsu",
    "sgn-be-fr": "sgn-BE-FR",
    "sgn-be-nl": "sgn-BE-NL",
    "sgn-ch-de": "sgn-CH-DE",
    "art-lojban": "art-lojban",
    "cel-gaulish": "cel-gaulish",
    "no-bok": "no-bok",
    "no-nyn": "no-nyn",
    "zh-guoyu": "zh-guoyu",
    "zh-hakka": "zh-hakka",
    "zh-min": "zh-min",
    "zh-min-nan": "zh-min-nan",
    "zh-xiang": "zh-xiang",
}


def validate_timezone(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigInvalidValueError()
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise ConfigInvalidValueError() from exc
    return value


def validate_locale(value: Any) -> str:
    """Full RFC 5646 well-formedness + case canonicalization. Not registry validity."""
    if not isinstance(value, str) or not value:
        raise ConfigInvalidValueError()
    tag = value.replace("_", "-")
    canonical = _GRANDFATHERED.get(tag.lower())
    if canonical is not None:
        return canonical

    parts = tag.split("-")
    if any(not p for p in parts):
        raise ConfigInvalidValueError()

    first = parts[0]
    if not _LANGUAGE.match(first):
        raise ConfigInvalidValueError()  # also refuses private-use-only "x-..."
    out = [first.lower()]
    i = 1

    # extlang: up to three 3-letter subtags, only after a 2-3 letter language.
    if len(first) <= 3:
        count = 0
        while i < len(parts) and count < 3 and _EXTLANG.match(parts[i]):
            out.append(parts[i].lower())
            i += 1
            count += 1

    if i < len(parts) and _SCRIPT.match(parts[i]):
        out.append(parts[i].title())
        i += 1
    if i < len(parts) and _REGION.match(parts[i]):
        out.append(parts[i].upper())
        i += 1

    seen_variants: set[str] = set()
    while i < len(parts) and _VARIANT.match(parts[i]):
        variant = parts[i].lower()
        if variant in seen_variants:
            raise ConfigInvalidValueError()
        seen_variants.add(variant)
        out.append(variant)
        i += 1

    seen_singletons: set[str] = set()
    while (
        i < len(parts) and len(parts[i]) == 1 and _ALNUM.match(parts[i]) and parts[i].lower() != "x"
    ):
        singleton = parts[i].lower()
        if singleton in seen_singletons:
            raise ConfigInvalidValueError()
        seen_singletons.add(singleton)
        out.append(singleton)
        i += 1
        body_start = i
        while i < len(parts) and 2 <= len(parts[i]) <= 8 and _ALNUM.match(parts[i]):
            out.append(parts[i].lower())
            i += 1
        if i == body_start:
            raise ConfigInvalidValueError()  # extension requires >= 1 body subtag

    if i < len(parts) and parts[i].lower() == "x":
        out.append("x")
        i += 1
        if i == len(parts):
            raise ConfigInvalidValueError()
        while i < len(parts):
            sub = parts[i]
            if not (1 <= len(sub) <= 8 and _ALNUM.match(sub)):
                raise ConfigInvalidValueError()
            out.append(sub.lower())
            i += 1

    if i != len(parts):
        raise ConfigInvalidValueError()
    return "-".join(out)
