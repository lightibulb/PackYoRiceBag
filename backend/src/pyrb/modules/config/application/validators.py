"""Typed value validators for configuration (Batch F).

Timezone: validated against the IANA database via zoneinfo. The tzdata package is
a declared dependency so validation is identical on CI and on Termux, where a
system zone database may be absent.

Locale: validated for WELL-FORMEDNESS against the RFC 5646 (BCP 47) subtag grammar
and normalized to canonical case. LIMITATION: this does NOT verify that a subtag is
registered in the IANA language-subtag registry. "zz-ZZ" is well-formed and is
accepted. Registry-backed validation would require a new dependency and is
recorded as an open limitation rather than silently claimed.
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


_LANGUAGE = re.compile(r"^[a-z]{2,3}$|^[a-z]{4}$|^[a-z]{5,8}$")
_SCRIPT = re.compile(r"^[A-Za-z]{4}$")
_REGION = re.compile(r"^[A-Za-z]{2}$|^[0-9]{3}$")
_VARIANT = re.compile(r"^[A-Za-z0-9]{5,8}$|^[0-9][A-Za-z0-9]{3}$")
_EXTENSION = re.compile(r"^[A-Za-z0-9]{2,8}$")
_PRIVATEUSE = re.compile(r"^[A-Za-z0-9]{1,8}$")


def validate_timezone(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigInvalidValueError()
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise ConfigInvalidValueError() from exc
    return value


def validate_locale(value: Any) -> str:
    """RFC 5646 well-formedness + canonical case. Not registry membership."""
    if not isinstance(value, str) or not value:
        raise ConfigInvalidValueError()
    parts = value.replace("_", "-").split("-")
    if not parts or not _LANGUAGE.match(parts[0].lower()):
        raise ConfigInvalidValueError()

    out = [parts[0].lower()]
    i = 1
    if i < len(parts) and _SCRIPT.match(parts[i]):
        out.append(parts[i].title())
        i += 1
    if i < len(parts) and _REGION.match(parts[i]):
        out.append(parts[i].upper())
        i += 1
    while i < len(parts) and _VARIANT.match(parts[i]):
        out.append(parts[i].lower())
        i += 1
    while i < len(parts):
        singleton = parts[i]
        if len(singleton) == 1 and singleton.lower() == "x":
            tail = parts[i + 1 :]
            if not tail or not all(_PRIVATEUSE.match(p) for p in tail):
                raise ConfigInvalidValueError()
            out.append("x")
            out.extend(p.lower() for p in tail)
            return "-".join(out)
        if len(singleton) != 1 or not singleton.isalnum():
            raise ConfigInvalidValueError()
        i += 1
        tail_start = i
        while i < len(parts) and len(parts[i]) != 1:
            i += 1
        body = parts[tail_start:i]
        if not body or not all(_EXTENSION.match(p) for p in body):
            raise ConfigInvalidValueError()
        out.append(singleton.lower())
        out.extend(p.lower() for p in body)
    return "-".join(out)
