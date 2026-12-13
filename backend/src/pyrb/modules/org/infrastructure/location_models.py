"""P2.4 storage-location ORM. Schema: org (extends the P1.3 hierarchy).

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>, matching migration 0028 raw SQL exactly. Two composite
self-FKs bind a parent to the SAME organization AND the SAME warehouse.
No relationships declared: explicit, depth-bounded loading only.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class StorageLocation(Base):
    __tablename__ = "storage_location"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_storage_location_org_id"),
        UniqueConstraint("warehouse_id", "id", name="uq_storage_location_warehouse_id"),
        UniqueConstraint("warehouse_id", "code", name="uq_storage_location_warehouse_code"),
        CheckConstraint(
            "location_type IN "
            "('zone','area','section','room','rack','shelf','bin','floor_location')",
            name="type_allowed",
        ),
        CheckConstraint(
            "purpose IN ('storage','receiving','dispatch','staging','quality_hold',"
            "'production_feed','production_output','damaged_goods','other')",
            name="purpose_allowed",
        ),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._/-]*$'", name="code_format"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_self_parent"),
        CheckConstraint(
            "floor_level IS NULL OR (floor_level >= -20 AND floor_level <= 200)",
            name="floor_level_range",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_storage_location_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "warehouse_id"],
            ["org.warehouse.organization_id", "org.warehouse.id"],
            name="fk_storage_location_warehouse_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parent_id"],
            ["org.storage_location.organization_id", "org.storage_location.id"],
            name="fk_storage_location_parent_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["warehouse_id", "parent_id"],
            ["org.storage_location.warehouse_id", "org.storage_location.id"],
            name="fk_storage_location_parent_warehouse",
            ondelete="RESTRICT",
        ),
        Index("ix_storage_location_organization_id", "organization_id"),
        Index("ix_storage_location_parent_id", "parent_id"),
        Index("ix_storage_location_warehouse_type", "warehouse_id", "location_type"),
        Index("ix_storage_location_warehouse_purpose", "warehouse_id", "purpose"),
        {"schema": "org"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location_type: Mapped[str] = mapped_column(String(24), nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    floor_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_storage_location_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_storage_location_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )
