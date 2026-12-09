"""config public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562). An eager facade would execute heavy application
imports whenever ANY submodule is imported, because importing a submodule
runs the parent package __init__. That dragged argon2 into pure domain
imports and created circular facade chains. Names resolve on first access.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.config.application.commands.settings import (
        handle_reset_value,
        handle_set_system_value,
        handle_set_value,
    )
    from pyrb.modules.config.application.dto import (
        ResolvedValue,
        SettingValueView,
    )
    from pyrb.modules.config.application.queries import (
        list_effective,
        list_effective_authorized,
        list_stored_authorized,
        list_stored_values,
        resolve_effective,
        resolved_view,
        value_view,
    )
    from pyrb.modules.config.application.registry import (
        definitions,
        get,
        register,
    )
    from pyrb.modules.config.application.resolver import (
        resolve,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "ResolvedValue": ("pyrb.modules.config.application.dto", "ResolvedValue"),
    "SettingValueView": ("pyrb.modules.config.application.dto", "SettingValueView"),
    "definitions": ("pyrb.modules.config.application.registry", "definitions"),
    "get": ("pyrb.modules.config.application.registry", "get"),
    "handle_reset_value": (
        "pyrb.modules.config.application.commands.settings",
        "handle_reset_value",
    ),
    "handle_set_system_value": (
        "pyrb.modules.config.application.commands.settings",
        "handle_set_system_value",
    ),
    "handle_set_value": ("pyrb.modules.config.application.commands.settings", "handle_set_value"),
    "list_effective": ("pyrb.modules.config.application.queries", "list_effective"),
    "list_effective_authorized": (
        "pyrb.modules.config.application.queries",
        "list_effective_authorized",
    ),
    "list_stored_authorized": ("pyrb.modules.config.application.queries", "list_stored_authorized"),
    "list_stored_values": ("pyrb.modules.config.application.queries", "list_stored_values"),
    "register": ("pyrb.modules.config.application.registry", "register"),
    "resolve": ("pyrb.modules.config.application.resolver", "resolve"),
    "resolve_effective": ("pyrb.modules.config.application.queries", "resolve_effective"),
    "resolved_view": ("pyrb.modules.config.application.queries", "resolved_view"),
    "value_view": ("pyrb.modules.config.application.queries", "value_view"),
}

__all__ = [
    "ResolvedValue",
    "SettingValueView",
    "definitions",
    "get",
    "handle_reset_value",
    "handle_set_system_value",
    "handle_set_value",
    "list_effective",
    "list_effective_authorized",
    "list_stored_authorized",
    "list_stored_values",
    "register",
    "resolve",
    "resolve_effective",
    "resolved_view",
    "value_view",
]


def __getattr__(name: str) -> Any:
    try:
        dotted, attr = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(import_module(dotted), attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
