"""Fiscal ORM models (P1.5). Schema: fiscal.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>, matching the explicit names created by migration 0011.
Unique constraints and indexes carry their full explicit names.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class FiscalYear(Base):
    __tablename__ = "fiscal_year"
    __table_args__ = (
        UniqueConstraint("organization_id", "label", name="uq_fiscal_year_org_label"),
        UniqueConstraint("organization_id", "id", name="uq_fiscal_year_org_id"),
        CheckConstraint("start_date < end_date", name="start_before_end"),
        CheckConstraint("status IN ('active','closed')", name="status_allowed"),
        CheckConstraint("length(label) > 0", name="label_not_empty"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_fiscal_year_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_fiscal_year_organization_id", "organization_id"),
        Index("ix_fiscal_year_org_dates", "organization_id", "start_date", "end_date"),
        {"schema": "fiscal"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class FiscalPeriod(Base):
    __tablename__ = "fiscal_period"
    __table_args__ = (
        UniqueConstraint("fiscal_year_id", "sequence", name="uq_fiscal_period_year_sequence"),
        UniqueConstraint("fiscal_year_id", "label", name="uq_fiscal_period_year_label"),
        CheckConstraint("start_date < end_date", name="start_before_end"),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint("status IN ('open','closed')", name="status_allowed"),
        CheckConstraint(
            "period_type IN ('monthly','quarterly','annual','custom')",
            name="period_type_allowed",
        ),
        CheckConstraint("length(label) > 0", name="label_not_empty"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_fiscal_period_organization",
            ondelete="RESTRICT",
        ),
        # Composite FK: a period cannot reference a year in another organization.
        ForeignKeyConstraint(
            ["organization_id", "fiscal_year_id"],
            ["fiscal.fiscal_year.organization_id", "fiscal.fiscal_year.id"],
            name="fk_fiscal_period_year_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["closed_by_id"],
            ["iam.user.id"],
            name="fk_fiscal_period_closed_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["reopened_by_id"],
            ["iam.user.id"],
            name="fk_fiscal_period_reopened_by",
            ondelete="RESTRICT",
        ),
        Index("ix_fiscal_period_fiscal_year_id", "fiscal_year_id"),
        Index("ix_fiscal_period_org_dates", "organization_id", "start_date", "end_date"),
        {"schema": "fiscal"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    fiscal_year_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default="open"
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
