"""Fiscal API schemas. end_date is EXCLUSIVE (decision D2)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

PeriodType = Literal["monthly", "quarterly", "annual", "custom"]


class FiscalYearCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    start_date: date
    end_date: date = Field(description="Exclusive upper bound.")


class PeriodCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    start_date: date
    end_date: date = Field(description="Exclusive upper bound.")
    period_type: PeriodType


class PeriodGenerateRequest(BaseModel):
    period_type: PeriodType


class PeriodReopenRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class FiscalYearResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    label: str
    start_date: date
    end_date: date
    status: str


class FiscalPeriodResponse(BaseModel):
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


class PeriodWindowResponse(BaseModel):
    period_id: uuid.UUID
    fiscal_year_id: uuid.UUID
    organization_id: uuid.UUID
    label: str
    sequence: int
    start_date: date
    end_date: date
    status: str
    is_open: bool
