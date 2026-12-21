"""P2.5 ORM models. Schema mdm. CHECK names are SUFFIXES (Base expands them to
ck_<table>_<suffix>) matching migration 0029 raw SQL exactly.

payload uses JSONB(none_as_null=True): Python None must become SQL NULL, not
JSON 'null' (the P2.2 RC1 defect class).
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class ImportJob(Base):
    __tablename__ = "import_job"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_import_job_org_id"),
        CheckConstraint(
            "entity_type IN ('party','product_category','product',"
            "'product_attribute','unit','product_unit','product_conversion')",
            name="entity_type_allowed",
        ),
        CheckConstraint("mode IN ('create_only')", name="mode_allowed"),
        CheckConstraint(
            "status IN ('uploaded','preview_ready','validation_failed','approved',"
            "'processing','completed','completed_with_errors','failed','expired')",
            name="status_allowed",
        ),
        CheckConstraint("file_sha256 ~ '^[0-9a-f]{64}$'", name="sha_format"),
        CheckConstraint("length(file_name) > 0", name="file_name_not_empty"),
        CheckConstraint("byte_size > 0", name="byte_size_positive"),
        CheckConstraint(
            "row_count >= 0 AND created_count >= 0 AND failed_count >= 0"
            " AND blocked_count >= 0 AND exists_count >= 0 AND warning_count >= 0",
            name="counts_non_negative",
        ),
        CheckConstraint(
            "status NOT IN"
            " ('approved','processing','completed','completed_with_errors','failed')"
            " OR previewed_at IS NOT NULL",
            name="preview_before_approval",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_import_job_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_import_job_org_status", "organization_id", "status"),
        Index("ix_import_job_org_entity", "organization_id", "entity_type"),
        Index("ix_import_job_org_sha", "organization_id", "file_sha256"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="create_only", server_default="create_only"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="uploaded", server_default="uploaded"
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    failed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    blocked_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    exists_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    warning_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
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
    previewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_import_job_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_import_job_approved_by", ondelete="RESTRICT"),
        nullable=True,
    )
    executed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_import_job_executed_by", ondelete="RESTRICT"),
        nullable=True,
    )


class ImportRow(Base):
    __tablename__ = "import_row"
    __table_args__ = (
        UniqueConstraint("job_id", "row_number", name="uq_import_row_job_number"),
        CheckConstraint(
            "status IN ('pending','blocked','created','failed','already_exists')",
            name="status_allowed",
        ),
        CheckConstraint("row_number >= 1", name="number_positive"),
        CheckConstraint("status <> 'created' OR entity_id IS NOT NULL", name="created_has_entity"),
        CheckConstraint("status <> 'blocked' OR error_code IS NOT NULL", name="blocked_has_error"),
        CheckConstraint("status <> 'failed' OR error_code IS NOT NULL", name="failed_has_error"),
        ForeignKeyConstraint(
            ["organization_id", "job_id"],
            ["mdm.import_job.organization_id", "mdm.import_job.id"],
            name="fk_import_row_job_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_import_row_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_import_row_organization_id", "organization_id"),
        Index("ix_import_row_job_status", "job_id", "status"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    natural_key: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    payload: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_field: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    warning_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
