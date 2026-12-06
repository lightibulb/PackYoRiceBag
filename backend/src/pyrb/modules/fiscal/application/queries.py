"""Fiscal read services and view builders.

Application owns the infrastructure import so routes stay thin (P0.2 D6).
end_date is EXCLUSIVE in every view (decision D2).
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.application.dto import FiscalPeriodView, FiscalYearView
from pyrb.modules.fiscal.domain.fiscal import FiscalYearNotFoundError
from pyrb.modules.fiscal.infrastructure.models import FiscalPeriod, FiscalYear
from pyrb.modules.fiscal.infrastructure.repositories import (
    FiscalPeriodRepository,
    FiscalYearRepository,
)


def year_view(year: FiscalYear) -> FiscalYearView:
    return FiscalYearView(
        id=year.id,
        organization_id=year.organization_id,
        label=year.label,
        start_date=year.start_date,
        end_date=year.end_date,
        status=year.status,
    )


def period_view(period: FiscalPeriod) -> FiscalPeriodView:
    return FiscalPeriodView(
        id=period.id,
        organization_id=period.organization_id,
        fiscal_year_id=period.fiscal_year_id,
        label=period.label,
        sequence=period.sequence,
        start_date=period.start_date,
        end_date=period.end_date,
        period_type=period.period_type,
        status=period.status,
        closed_at=period.closed_at,
        reopened_at=period.reopened_at,
    )


def list_years(session: SASession, org_id: uuid.UUID) -> list[FiscalYearView]:
    return [year_view(y) for y in FiscalYearRepository(session).list_in_org(org_id)]


def list_periods_in_year(
    session: SASession, org_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> list[FiscalPeriodView]:
    year = FiscalYearRepository(session).get_in_org(fiscal_year_id, org_id)
    if year is None:
        raise FiscalYearNotFoundError()
    return [period_view(p) for p in FiscalPeriodRepository(session).list_in_year(year.id)]
