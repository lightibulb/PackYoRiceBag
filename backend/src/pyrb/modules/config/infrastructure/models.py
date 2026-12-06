"""Config value ORM model. Schema: config.

CheckConstraint names are suffixes; Base metadata expands them to ck_<table>_<suffix>,
matching the explicit names created by migration 0013.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class SettingValue(Base):
    __tablename__ = "setting_value"
    __table_args__ = (
        UniqueConstraint(
            "key",
            "scope",
            "organization_id",
            "branch_id",
            name="uq_config_setting_value_scope",
        ),
        CheckConstraint(
            "scope IN ('system','organization','branch')",
            name="scope",
        ),
        CheckConstraint(
            "(scope = 'system' AND organization_id IS NULL AND branch_id IS NULL) "
            "OR (scope = 'organization' AND organization_id IS NOT NULL AND branch_id IS NULL) "
            "OR (scope = 'branch' AND organization_id IS NOT NULL AND branch_id IS NOT NULL)",
            name="scope_shape",
        ),
        CheckConstraint("version >= 1", name="version"),
        CheckConstraint("length(key) > 0", name="key"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_config_setting_value_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_config_setting_value_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_config_setting_value_updated_by",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_config_setting_value_lookup",
            "key",
            "scope",
            "organization_id",
            "branch_id",
        ),
        Index("ix_config_setting_value_org", "organization_id", "key"),
        {"schema": "config"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    # JSONB holds any JSON value: string, int, bool, object. The registry validator
    # owns the real type; Any here is deliberate, not a typing shortcut.
    value: Mapped[Any] = mapped_column("value", JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
