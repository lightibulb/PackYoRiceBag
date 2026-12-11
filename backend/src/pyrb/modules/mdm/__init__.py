"""mdm public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562), matching iam/org/fiscal/config: an eager facade
would execute heavy application imports whenever ANY submodule is imported.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.mdm.application.dto import (
        DuplicateWarning,
        PartyAddressView,
        PartyContactView,
        PartyRoleView,
        PartyView,
    )
    from pyrb.modules.mdm.application.errors import (
        PartyInactiveError,
        PartyNotFoundError,
    )
    from pyrb.modules.mdm.application.queries import get_party, has_active_role
    from pyrb.modules.mdm.application.rules import ROLE_CODES

_LAZY: dict[str, tuple[str, str]] = {
    "DuplicateWarning": ("pyrb.modules.mdm.application.dto", "DuplicateWarning"),
    "PartyAddressView": ("pyrb.modules.mdm.application.dto", "PartyAddressView"),
    "PartyContactView": ("pyrb.modules.mdm.application.dto", "PartyContactView"),
    "PartyInactiveError": ("pyrb.modules.mdm.application.errors", "PartyInactiveError"),
    "PartyNotFoundError": ("pyrb.modules.mdm.application.errors", "PartyNotFoundError"),
    "PartyRoleView": ("pyrb.modules.mdm.application.dto", "PartyRoleView"),
    "PartyView": ("pyrb.modules.mdm.application.dto", "PartyView"),
    "ROLE_CODES": ("pyrb.modules.mdm.application.rules", "ROLE_CODES"),
    "get_party": ("pyrb.modules.mdm.application.queries", "get_party"),
    "has_active_role": ("pyrb.modules.mdm.application.queries", "has_active_role"),
}

__all__ = [
    "ROLE_CODES",
    "DuplicateWarning",
    "PartyAddressView",
    "PartyContactView",
    "PartyInactiveError",
    "PartyNotFoundError",
    "PartyRoleView",
    "PartyView",
    "get_party",
    "has_active_role",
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
