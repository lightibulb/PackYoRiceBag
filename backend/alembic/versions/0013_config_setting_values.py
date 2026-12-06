"""config setting values

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-06

Stores override values for system/organization/branch configuration. Setting
definitions (keys, types, defaults, allowed scopes) live in code, not in this table
(decision D8): definitions can evolve without migrating values.

Scope model:
  scope = 'system'       -> org_id NULL, branch_id NULL
  scope = 'organization' -> org_id set, branch_id NULL
  scope = 'branch'       -> org_id set, branch_id set

Unique per (key, scope, org_id, branch_id). Composite FK ties branch to org.
Optimistic concurrency via `version` (1 on create, increment on update).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS config")

    op.create_table(
        "setting_value",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_config_setting_value"),
        sa.UniqueConstraint(
            "key",
            "scope",
            "organization_id",
            "branch_id",
            name="uq_config_setting_value_scope",
        ),
        sa.CheckConstraint(
            "scope IN ('system','organization','branch')",
            name="ck_config_setting_value_scope",
        ),
        sa.CheckConstraint(
            "(scope = 'system' AND organization_id IS NULL AND branch_id IS NULL) "
            "OR (scope = 'organization' AND organization_id IS NOT NULL AND branch_id IS NULL) "
            "OR (scope = 'branch' AND organization_id IS NOT NULL AND branch_id IS NOT NULL)",
            name="ck_config_setting_value_scope_shape",
        ),
        sa.CheckConstraint("version >= 1", name="ck_config_setting_value_version"),
        sa.CheckConstraint("length(key) > 0", name="ck_config_setting_value_key"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_config_setting_value_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_config_setting_value_branch_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_config_setting_value_updated_by",
            ondelete="RESTRICT",
        ),
        schema="config",
    )
    op.create_index(
        "ix_config_setting_value_lookup",
        "setting_value",
        ["key", "scope", "organization_id", "branch_id"],
        schema="config",
    )
    op.create_index(
        "ix_config_setting_value_org",
        "setting_value",
        ["organization_id", "key"],
        schema="config",
    )


def downgrade() -> None:
    op.drop_table("setting_value", schema="config")
    op.execute("DROP SCHEMA IF EXISTS config")
