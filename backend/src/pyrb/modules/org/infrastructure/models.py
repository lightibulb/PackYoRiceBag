"""Organizational hierarchy ORM models (P1.3).

Schema: org.
Enforces multi-tenant isolation via composite foreign keys. A warehouse cannot
reference a branch belonging to a different organization.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class Organization(Base):
    __tablename__ = "organization"
    __table_args__ = (
        UniqueConstraint("code", name="uq_organization_code"),
        CheckConstraint("length(code) > 0", name="code_not_empty"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        {"schema": "org"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Branch(Base):
    __tablename__ = "branch"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_branch_org_code"),
        # Composite unique constraint to allow warehouses to reference (org_id, branch_id)
        UniqueConstraint("organization_id", "id", name="uq_branch_org_id"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_branch_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_branch_organization_id", "organization_id"),
        {"schema": "org"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Warehouse(Base):
    __tablename__ = "warehouse"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_warehouse_org_id"),
        UniqueConstraint("organization_id", "code", name="uq_warehouse_org_code"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_warehouse_organization",
            ondelete="RESTRICT",
        ),
        # Composite FK ensures warehouse branch belongs to the same organization
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_warehouse_branch_org",
            ondelete="RESTRICT",
        ),
        Index("ix_warehouse_organization_id", "organization_id"),
        Index("ix_warehouse_branch_id", "branch_id"),
        {"schema": "org"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
