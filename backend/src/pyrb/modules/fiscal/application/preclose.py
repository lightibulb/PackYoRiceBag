"""Pre-close validation extension point (decision D7).

Future accounting and operational modules register validators here. P1.5 ships NO
validators, because the modules that would supply reconciliation checks do not exist.

Behaviour with zero validators: closing proceeds and the audit event records
pre_close_validators as an empty list. That is an honest statement that no reconciliation
ran -- it is NOT a fabricated successful reconciliation.

This registry is explicit, named module state with a reset hook for tests. It is not
hidden configuration.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.domain.fiscal import FiscalPreCloseBlockedError
from pyrb.modules.fiscal.infrastructure.models import FiscalPeriod


class PreCloseValidator(Protocol):
    """A validator raises to block closing. Returning normally means 'no objection'."""

    name: str

    def validate(self, session: SASession, *, period: FiscalPeriod) -> None: ...


_VALIDATORS: list[PreCloseValidator] = []


def register_validator(validator: PreCloseValidator) -> None:
    if any(existing.name == validator.name for existing in _VALIDATORS):
        raise ValueError(f"pre-close validator already registered: {validator.name}")
    _VALIDATORS.append(validator)


def clear_validators() -> None:
    """Test hook. Not used by runtime code paths."""
    _VALIDATORS.clear()


def registered_names() -> tuple[str, ...]:
    return tuple(validator.name for validator in _VALIDATORS)


def run_pre_close(session: SASession, *, period: FiscalPeriod) -> tuple[str, ...]:
    """Run every registered validator. Any objection blocks the close."""
    names = registered_names()
    for validator in _VALIDATORS:
        try:
            validator.validate(session, period=period)
        except FiscalPreCloseBlockedError:
            raise
        except Exception as exc:
            raise FiscalPreCloseBlockedError() from exc
    return names
