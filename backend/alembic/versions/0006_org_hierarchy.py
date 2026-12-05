"""org hierarchy and composite foreign keys

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-04

Creates the org schema and organizational hierarchy.
Enforces warehouse-to-branch organizational consistency via composite FK.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS org")

    op.create_table(
        "organization",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organization"),
        sa.UniqueConstraint("code", name="uq_organization_code"),
        sa.CheckConstraint("length(code) > 0", name="ck_organization_code_not_empty"),
        schema="org",
    )

    op.create_table(
        "branch",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_branch"),
        sa.UniqueConstraint("organization_id", "code", name="uq_branch_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_branch_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_branch_organization",
            ondelete="RESTRICT",
        ),
        schema="org",
    )
    op.create_index("ix_branch_organization_id", "branch", ["organization_id"], schema="org")

    op.create_table(
        "warehouse",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_warehouse"),
        sa.UniqueConstraint("organization_id", "code", name="uq_warehouse_org_code"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_warehouse_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_warehouse_branch_org",
            ondelete="RESTRICT",
        ),
        schema="org",
    )
    op.create_index("ix_warehouse_organization_id", "warehouse", ["organization_id"], schema="org")
    op.create_index("ix_warehouse_branch_id", "warehouse", ["branch_id"], schema="org")


def downgrade() -> None:
    op.drop_table("warehouse", schema="org")
    op.drop_table("branch", schema="org")
    op.drop_table("organization", schema="org")
    op.execute("DROP SCHEMA IF EXISTS org")
