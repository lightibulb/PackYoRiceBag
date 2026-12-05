"""audit event table and immutability protection

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05

Creates the audit schema and append-only event table. A BEFORE UPDATE OR DELETE
trigger blocks mutation at the database level. Application code provides no
update/delete paths. Full role-separation hardening (REVOKE UPDATE/DELETE from the
runtime role per ADR-DB-014) is the documented production step.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS audit")

    op.create_table(
        "event",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "persisted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_display", sa.String(length=255), nullable=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("warehouse_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("request_id", sa.String(length=120), nullable=True),
        sa.Column("correlation_id", sa.String(length=120), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("client_ip", sa.String(length=45), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_event"),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["iam.user.id"],
            name="fk_audit_event_actor_user",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "actor_type IN ('user','system','service','anonymous')",
            name="ck_audit_event_actor_type",
        ),
        sa.CheckConstraint(
            "outcome IN ('success','denied','failed')",
            name="ck_audit_event_outcome",
        ),
        sa.CheckConstraint(
            "category IN ('auth','access_control','organizational','system_config','business')",
            name="ck_audit_event_category",
        ),
        schema="audit",
    )

    op.create_index(
        "ix_audit_event_org_occurred", "event", ["org_id", "occurred_at"], schema="audit"
    )
    op.create_index("ix_audit_event_action", "event", ["action"], schema="audit")
    op.create_index("ix_audit_event_actor_user", "event", ["actor_user_id"], schema="audit")
    op.create_index(
        "ix_audit_event_resource", "event", ["resource_type", "resource_id"], schema="audit"
    )
    op.create_index("ix_audit_event_correlation", "event", ["correlation_id"], schema="audit")

    op.execute(
        "CREATE FUNCTION audit.fn_event_immutable() RETURNS trigger AS $fn$\n"
        "BEGIN\n"
        "    RAISE EXCEPTION 'audit.event_immutable' USING ERRCODE = '23514';\n"
        "END\n"
        "$fn$ LANGUAGE plpgsql;"
    )
    op.execute(
        "CREATE TRIGGER tg_audit_event_immutable\n"
        "BEFORE UPDATE OR DELETE ON audit.event\n"
        "FOR EACH ROW EXECUTE FUNCTION audit.fn_event_immutable();"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tg_audit_event_immutable ON audit.event")
    op.execute("DROP FUNCTION IF EXISTS audit.fn_event_immutable()")
    op.drop_table("event", schema="audit")
    op.execute("DROP SCHEMA IF EXISTS audit")
