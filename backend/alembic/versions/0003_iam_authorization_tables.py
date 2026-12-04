"""iam authorization tables and permission catalogue

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-04

Hand-reviewed (P0.3 D12). Additive and reversible. org_id columns intentionally carry
no foreign key until P1.3 (ADR-019); P1.3 adds them via expand-contract.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from pyrb.modules.iam.application.permissions import CATALOGUE
from pyrb.platform.ids import uuid7

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCOPE_TRIGGER = """
CREATE FUNCTION iam.fn_grant_role_scope() RETURNS trigger AS $fn$
DECLARE
    role_org uuid;
    member_org uuid;
BEGIN
    SELECT org_id INTO role_org FROM iam.role WHERE id = NEW.role_id;
    SELECT org_id INTO member_org FROM iam.membership WHERE id = NEW.membership_id;
    IF role_org IS NOT NULL AND role_org <> member_org THEN
        RAISE EXCEPTION 'iam.grant_role_scope_violation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.create_table(
        "permission",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("module", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_permission"),
        sa.UniqueConstraint("code", name="uq_permission_code"),
        sa.CheckConstraint(
            "code ~ '^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$'",
            name="ck_permission_code_format",
        ),
        schema="iam",
    )

    op.create_table(
        "role",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_role"),
        sa.CheckConstraint("length(name) > 0", name="ck_role_name_not_empty"),
        sa.CheckConstraint("NOT is_system OR org_id IS NULL", name="ck_role_system_scope"),
        schema="iam",
    )
    op.create_index(
        "uq_role_system_name",
        "role",
        ["name"],
        unique=True,
        schema="iam",
        postgresql_where=sa.text("org_id IS NULL"),
    )
    op.create_index(
        "uq_role_org_name",
        "role",
        ["org_id", "name"],
        unique=True,
        schema="iam",
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )
    op.create_index("ix_role_org_id", "role", ["org_id"], schema="iam")

    op.create_table(
        "membership",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.PrimaryKeyConstraint("id", name="pk_membership"),
        sa.UniqueConstraint("user_id", "org_id", name="uq_membership_user_org"),
        sa.UniqueConstraint("org_id", "id", name="uq_membership_org_id"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["iam.user.id"], name="fk_membership_user", ondelete="RESTRICT"
        ),
        schema="iam",
    )
    op.create_index("ix_membership_user_id", "membership", ["user_id"], schema="iam")
    op.create_index("ix_membership_org_id", "membership", ["org_id"], schema="iam")

    op.create_table(
        "role_permission",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_role_permission"),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permission_role_perm"),
        sa.ForeignKeyConstraint(
            ["role_id"], ["iam.role.id"], name="fk_role_permission_role", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["iam.permission.id"],
            name="fk_role_permission_permission",
            ondelete="RESTRICT",
        ),
        schema="iam",
    )
    op.create_index("ix_role_permission_role_id", "role_permission", ["role_id"], schema="iam")
    op.create_index(
        "ix_role_permission_permission_id", "role_permission", ["permission_id"], schema="iam"
    )

    op.create_table(
        "grant",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("granted_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_grant"),
        sa.ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["iam.membership.org_id", "iam.membership.id"],
            name="fk_grant_membership_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["iam.role.id"], name="fk_grant_role", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_id"],
            ["iam.user.id"],
            name="fk_grant_granted_by",
            ondelete="RESTRICT",
        ),
        schema="iam",
    )
    op.create_index(
        "uq_grant_active",
        "grant",
        ["membership_id", "role_id"],
        unique=True,
        schema="iam",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index("ix_grant_membership_id", "grant", ["membership_id"], schema="iam")
    op.create_index("ix_grant_role_id", "grant", ["role_id"], schema="iam")

    op.execute(_SCOPE_TRIGGER)
    op.execute(
        "CREATE TRIGGER tg_grant_role_scope BEFORE INSERT OR UPDATE ON iam.grant "
        "FOR EACH ROW EXECUTE FUNCTION iam.fn_grant_role_scope()"
    )

    bind = op.get_bind()
    statement = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description)"
    )
    for code, description in CATALOGUE:
        bind.execute(
            statement,
            {
                "id": uuid7(),
                "code": code,
                "module": code.split(":", 1)[0],
                "description": description,
            },
        )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tg_grant_role_scope ON iam.grant")
    op.execute("DROP FUNCTION IF EXISTS iam.fn_grant_role_scope()")
    op.drop_table("grant", schema="iam")
    op.drop_table("role_permission", schema="iam")
    op.drop_table("membership", schema="iam")
    op.drop_table("role", schema="iam")
    op.drop_table("permission", schema="iam")
