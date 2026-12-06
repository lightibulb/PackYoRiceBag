"""Fiscal read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class FiscalYearView:
    id: uuid.UUID
    organization_id: uuid.UUID
    label: str
    start_date: date
    end_date: date
    status: str


@dataclass(frozen=True)
class FiscalPeriodView:
    id: uuid.UUID
    organization_id: uuid.UUID
    fiscal_year_id: uuid.UUID
    label: str
    sequence: int
    start_date: date
    end_date: date
    period_type: str
    status: str
    closed_at: datetime | None
    reopened_at: datetime | None
