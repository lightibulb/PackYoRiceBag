"""Reusable closed-period policy for future business modules (section 6.3).

resolve_for_date answers 'which period covers this date'. require_open_period answers
'may a transaction dated here proceed'. Neither implements any business posting rule.

lock=True takes FOR SHARE on the matched period row, which conflicts with a concurrent
close's FOR UPDATE. A future module that must not race a close should call with
lock=True inside its own transaction. lock=False is an advisory read only.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.domain.fiscal import (
    STATUS_OPEN,
    FiscalAmbiguousPeriodError,
    FiscalDateNotCoveredError,
    FiscalPeriodClosedError,
)
from pyrb.modules.fiscal.infrastructure.repositories import FiscalPeriodRepository


@dataclass(frozen=True)
class PeriodWindow:
    period_id: uuid.UUID
    fiscal_year_id: uuid.UUID
    organization_id: uuid.UUID
    label: str
    sequence: int
    start_date: date
    end_date: date
    status: str

    @property
    def is_open(self) -> bool:
        return self.status == STATUS_OPEN


def resolve_for_date(
    session: SASession, *, org_id: uuid.UUID, on_date: date, lock: bool = False
) -> PeriodWindow:
    matches = FiscalPeriodRepository(session).containing_date(org_id, on_date, lock=lock)
    if not matches:
        raise FiscalDateNotCoveredError()
    if len(matches) > 1:
        raise FiscalAmbiguousPeriodError()
    period = matches[0]
    return PeriodWindow(
        period_id=period.id,
        fiscal_year_id=period.fiscal_year_id,
        organization_id=period.organization_id,
        label=period.label,
        sequence=period.sequence,
        start_date=period.start_date,
        end_date=period.end_date,
        status=period.status,
    )


def require_open_period(
    session: SASession, *, org_id: uuid.UUID, on_date: date, lock: bool = False
) -> PeriodWindow:
    window = resolve_for_date(session, org_id=org_id, on_date=on_date, lock=lock)
    if not window.is_open:
        raise FiscalPeriodClosedError()
    return window
