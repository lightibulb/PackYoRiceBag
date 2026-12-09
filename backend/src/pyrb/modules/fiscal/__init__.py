"""fiscal public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562). An eager facade would execute heavy application
imports whenever ANY submodule is imported, because importing a submodule
runs the parent package __init__. That dragged argon2 into pure domain
imports and created circular facade chains. Names resolve on first access.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.fiscal.application.commands.periods import (
        handle_close_period,
        handle_create_period,
        handle_generate_periods,
        handle_reopen_period,
    )
    from pyrb.modules.fiscal.application.commands.years import (
        handle_close_fiscal_year,
        handle_create_fiscal_year,
    )
    from pyrb.modules.fiscal.application.dto import (
        FiscalPeriodView,
        FiscalYearView,
    )
    from pyrb.modules.fiscal.application.policy import (
        PeriodWindow,
        require_open_period,
        resolve_for_date,
    )
    from pyrb.modules.fiscal.application.preclose import (
        register_validator,
    )
    from pyrb.modules.fiscal.application.queries import (
        list_periods_in_year,
        list_years,
        period_view,
        year_view,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "FiscalPeriodView": ("pyrb.modules.fiscal.application.dto", "FiscalPeriodView"),
    "FiscalYearView": ("pyrb.modules.fiscal.application.dto", "FiscalYearView"),
    "PeriodWindow": ("pyrb.modules.fiscal.application.policy", "PeriodWindow"),
    "handle_close_fiscal_year": (
        "pyrb.modules.fiscal.application.commands.years",
        "handle_close_fiscal_year",
    ),
    "handle_close_period": (
        "pyrb.modules.fiscal.application.commands.periods",
        "handle_close_period",
    ),
    "handle_create_fiscal_year": (
        "pyrb.modules.fiscal.application.commands.years",
        "handle_create_fiscal_year",
    ),
    "handle_create_period": (
        "pyrb.modules.fiscal.application.commands.periods",
        "handle_create_period",
    ),
    "handle_generate_periods": (
        "pyrb.modules.fiscal.application.commands.periods",
        "handle_generate_periods",
    ),
    "handle_reopen_period": (
        "pyrb.modules.fiscal.application.commands.periods",
        "handle_reopen_period",
    ),
    "list_periods_in_year": ("pyrb.modules.fiscal.application.queries", "list_periods_in_year"),
    "list_years": ("pyrb.modules.fiscal.application.queries", "list_years"),
    "period_view": ("pyrb.modules.fiscal.application.queries", "period_view"),
    "register_validator": ("pyrb.modules.fiscal.application.preclose", "register_validator"),
    "require_open_period": ("pyrb.modules.fiscal.application.policy", "require_open_period"),
    "resolve_for_date": ("pyrb.modules.fiscal.application.policy", "resolve_for_date"),
    "year_view": ("pyrb.modules.fiscal.application.queries", "year_view"),
}

__all__ = [
    "FiscalPeriodView",
    "FiscalYearView",
    "PeriodWindow",
    "handle_close_fiscal_year",
    "handle_close_period",
    "handle_create_fiscal_year",
    "handle_create_period",
    "handle_generate_periods",
    "handle_reopen_period",
    "list_periods_in_year",
    "list_years",
    "period_view",
    "register_validator",
    "require_open_period",
    "resolve_for_date",
    "year_view",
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
