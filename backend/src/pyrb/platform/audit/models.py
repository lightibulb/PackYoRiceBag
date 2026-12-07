"""Audit event ORM model. Append-only; see migrations 0009 and 0017.

CheckConstraint names are SUFFIXES: Base metadata expands them to ck_event_<suffix>,
which is exactly what migration 0017 creates. The historical ck_audit_event_* names
could never match, because the naming convention uses the table name ("event") and
does not include the schema.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class AuditEvent(Base):
    __tablename__ = "event"
    __table_args__ = (
        CheckConstraint("actor_type IN ('user','system','service','anonymous')", name="actor_type"),
        CheckConstraint("outcome IN ('success','denied','failed')", name="outcome"),
        CheckConstraint(
            "category IN ('auth','access_control','organizational','system_config',"
            "'business','fiscal')",
            name="category",
        ),
        CheckConstraint("severity IN ('info','warning','critical')", name="severity"),
        CheckConstraint("schema_version >= 1", name="schema_version"),
        CheckConstraint(
            "actor_type <> 'user' OR actor_user_id IS NOT NULL", name="actor_consistency"
        ),
        Index("ix_audit_event_org_occurred", "org_id", "occurred_at"),
        Index("ix_audit_event_action", "action"),
        Index("ix_audit_event_actor_user", "actor_user_id"),
        Index("ix_audit_event_resource", "resource_type", "resource_id"),
        Index("ix_audit_event_correlation", "correlation_id"),
        {"schema": "audit"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor_type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_audit_event_actor_user", ondelete="RESTRICT"),
        nullable=True,
    )
    actor_display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    org_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="info", server_default="info"
    )
    request_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)
    schema_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
