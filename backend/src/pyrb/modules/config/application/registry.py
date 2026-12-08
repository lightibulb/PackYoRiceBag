"""Typed setting definitions. Single source of truth for keys, types, defaults,
allowed scopes. Definitions live in code (D8), only VALUES are persisted in the DB.

The registry is module state: registration happens at import time via register().
Tests may call register() to add test-only definitions; unregister_test_keys()
cleans them up in a fixture.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from pyrb.modules.config.application.validators import (
    validate_locale,
    validate_timezone,
)
from pyrb.platform.errors import AppError


class ConfigKeyUnknownError(AppError):
    status_code = 404
    code = "config.key_unknown"
    title = "Unknown Configuration Key"
    safe_detail = "The configuration key is not registered."


class ConfigScopeNotAllowedError(AppError):
    status_code = 400
    code = "config.scope_not_allowed"
    title = "Scope Not Allowed"
    safe_detail = "This key does not support an override at the requested scope."


class ConfigInvalidValueError(AppError):
    status_code = 422
    code = "config.invalid_value"
    title = "Invalid Configuration Value"
    safe_detail = "The supplied value does not satisfy the key's type or validation rules."


class ConfigKeyUnsetError(AppError):
    status_code = 404
    code = "config.key_unset"
    title = "Configuration Key Unset"
    safe_detail = "This key has no stored value and no default."


SCOPE_SYSTEM: Final = "system"
SCOPE_ORGANIZATION: Final = "organization"
SCOPE_BRANCH: Final = "branch"
ALL_SCOPES: Final = frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION, SCOPE_BRANCH})


ValueType = str | int | Decimal | bool | date | None
Validator = Callable[[Any], ValueType]


def _validate_string(v: Any) -> str:
    if not isinstance(v, str):
        raise ConfigInvalidValueError()
    return v


def _validate_int(v: Any) -> int:
    # Separate checks so the type checker can narrow; bool is an int subclass.
    if isinstance(v, bool):
        raise ConfigInvalidValueError()
    if not isinstance(v, int):
        raise ConfigInvalidValueError()
    return v


def _validate_decimal(v: Any) -> Decimal:
    try:
        if isinstance(v, bool):
            raise ConfigInvalidValueError()
        return Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ConfigInvalidValueError() from exc


def _validate_bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise ConfigInvalidValueError()
    return v


def _validate_date(v: Any) -> date:
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return date.fromisoformat(v)
        except ValueError as exc:
            raise ConfigInvalidValueError() from exc
    raise ConfigInvalidValueError()


def _make_enum_validator(allowed: frozenset[str]) -> Validator:
    def _validate(v: Any) -> str:
        if not isinstance(v, str) or v not in allowed:
            raise ConfigInvalidValueError()
        return v

    return _validate


_DATE_FORMAT_PATTERN = re.compile(
    r"^(YYYY[-/\.]MM[-/\.]DD|DD[-/\.]MM[-/\.]YYYY|MM[-/\.]DD[-/\.]YYYY)$"
)


def _validate_date_format(v: Any) -> str:
    s = _validate_string(v)
    if not _DATE_FORMAT_PATTERN.match(s):
        raise ConfigInvalidValueError()
    return s


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    description: str
    value_type: str
    validate: Validator
    allowed_scopes: frozenset[str]
    default: Any = None
    sensitive: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def accepts_scope(self, scope: str) -> bool:
        return scope in self.allowed_scopes


_REGISTRY: dict[str, SettingDefinition] = {}


def register(definition: SettingDefinition) -> None:
    if definition.key in _REGISTRY:
        raise ValueError(f"duplicate registration for key {definition.key!r}")
    if not definition.allowed_scopes.issubset(ALL_SCOPES):
        raise ValueError(f"unknown scope in allowed_scopes for {definition.key!r}")
    _REGISTRY[definition.key] = definition


def unregister_test_keys(*keys: str) -> None:
    """Test hook only. Production keys are never unregistered at runtime."""
    for key in keys:
        _REGISTRY.pop(key, None)


def get(key: str) -> SettingDefinition | None:
    return _REGISTRY.get(key)


def all_keys() -> tuple[str, ...]:
    return tuple(sorted(_REGISTRY))


def definitions() -> tuple[SettingDefinition, ...]:
    return tuple(_REGISTRY[k] for k in sorted(_REGISTRY))


# --- Foundation settings (D8, §12) ---

register(
    SettingDefinition(
        key="org.default_timezone",
        description="IANA timezone for date/time interpretation within an organization.",
        value_type="string",
        validate=validate_timezone,
        allowed_scopes=frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION, SCOPE_BRANCH}),
        default="UTC",
    )
)

register(
    SettingDefinition(
        key="org.default_currency",
        description="ISO 4217 default currency for the organization's operational records.",
        value_type="string",
        validate=_make_enum_validator(frozenset({"PKR", "USD", "EUR", "GBP", "AED", "INR", "CNY"})),
        allowed_scopes=frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION, SCOPE_BRANCH}),
        default=None,
    )
)

register(
    SettingDefinition(
        key="org.date_format",
        description="Preferred display date format.",
        value_type="string",
        validate=_validate_date_format,
        allowed_scopes=frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION}),
        default="YYYY-MM-DD",
    )
)

register(
    SettingDefinition(
        key="org.default_unit",
        description="Canonical mass unit for physical quantity records (kg, g, maund, quintal).",
        value_type="string",
        validate=_make_enum_validator(frozenset({"kg", "g", "maund", "quintal", "tonne"})),
        allowed_scopes=frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION}),
        default="kg",
    )
)

register(
    SettingDefinition(
        key="org.locale",
        description="BCP 47 locale tag for formatting numbers, dates, and messages.",
        value_type="string",
        validate=validate_locale,
        allowed_scopes=frozenset({SCOPE_SYSTEM, SCOPE_ORGANIZATION}),
        default="en",
    )
)
