"""Fiscal repositories. Named-intent, org-scoped, never committing.

Locking strategy (D4):
  - Fiscal-year creation serializes on a transaction-scoped advisory lock keyed by
    organization, because the parent row lives in another module's schema.
  - Period writes take SELECT ... FOR UPDATE on the parent fiscal_year row, then
    validate overlap inside that lock. This prevents concurrent overlapping inserts.
  - Period state transitions take FOR UPDATE on the period row.
  - Date-policy readers may take FOR SHARE (read=True) so a concurrent close blocks.

populate_existing=True is mandatory on every locking read: without it SQLAlchemy
returns the stale identity-map instance and the post-lock predicate re-check is a lie.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.domain.fiscal import STATUS_OPEN
from pyrb.modules.fiscal.infrastructure.models import FiscalPeriod, FiscalYear


class FiscalYearRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def lock_organization(self, org_id: uuid.UUID) -> None:
        """Transaction-scoped advisory lock. Released automatically at commit/rollback."""
        self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
            {"lock_key": f"fiscal.year:{org_id}"},
        )

    def get_in_org(self, year_id: uuid.UUID, org_id: uuid.UUID) -> FiscalYear | None:
        stmt = select(FiscalYear).where(
            FiscalYear.id == year_id, FiscalYear.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, year_id: uuid.UUID, org_id: uuid.UUID) -> FiscalYear | None:
        stmt = (
            select(FiscalYear)
            .where(FiscalYear.id == year_id, FiscalYear.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_org(self, org_id: uuid.UUID) -> list[FiscalYear]:
        stmt = (
            select(FiscalYear)
            .where(FiscalYear.organization_id == org_id)
            .order_by(FiscalYear.start_date, FiscalYear.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def intervals_in_org(self, org_id: uuid.UUID) -> list[tuple[date, date]]:
        return [(y.start_date, y.end_date) for y in self.list_in_org(org_id)]

    def add(self, year: FiscalYear) -> None:
        self._session.add(year)


class FiscalPeriodRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, period_id: uuid.UUID, org_id: uuid.UUID) -> FiscalPeriod | None:
        stmt = select(FiscalPeriod).where(
            FiscalPeriod.id == period_id, FiscalPeriod.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, period_id: uuid.UUID, org_id: uuid.UUID) -> FiscalPeriod | None:
        stmt = (
            select(FiscalPeriod)
            .where(FiscalPeriod.id == period_id, FiscalPeriod.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_year(self, year_id: uuid.UUID) -> list[FiscalPeriod]:
        stmt = (
            select(FiscalPeriod)
            .where(FiscalPeriod.fiscal_year_id == year_id)
            .order_by(FiscalPeriod.sequence, FiscalPeriod.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(self, org_id: uuid.UUID) -> list[FiscalPeriod]:
        stmt = (
            select(FiscalPeriod)
            .where(FiscalPeriod.organization_id == org_id)
            .order_by(FiscalPeriod.start_date, FiscalPeriod.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def intervals_in_year(self, year_id: uuid.UUID) -> list[tuple[date, date]]:
        return [(p.start_date, p.end_date) for p in self.list_in_year(year_id)]

    def next_sequence(self, year_id: uuid.UUID) -> int:
        stmt = select(func.max(FiscalPeriod.sequence)).where(FiscalPeriod.fiscal_year_id == year_id)
        current = self._session.execute(stmt).scalar_one_or_none()
        return int(current or 0) + 1

    def containing_date(
        self, org_id: uuid.UUID, on_date: date, *, lock: bool = False
    ) -> list[FiscalPeriod]:
        """Half-open containment: start_date <= on_date < end_date."""
        stmt = select(FiscalPeriod).where(
            FiscalPeriod.organization_id == org_id,
            FiscalPeriod.start_date <= on_date,
            FiscalPeriod.end_date > on_date,
        )
        if lock:
            stmt = stmt.with_for_update(read=True).execution_options(populate_existing=True)
        return list(self._session.execute(stmt).scalars().all())

    def open_count_in_year(self, year_id: uuid.UUID) -> int:
        """Number of OPEN periods. Year close requires this to be zero."""
        stmt = (
            select(func.count())
            .select_from(FiscalPeriod)
            .where(
                FiscalPeriod.fiscal_year_id == year_id,
                FiscalPeriod.status == STATUS_OPEN,
            )
        )
        return int(self._session.execute(stmt).scalar_one())

    def add(self, period: FiscalPeriod) -> None:
        self._session.add(period)
