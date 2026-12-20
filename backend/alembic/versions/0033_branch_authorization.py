"""Branch-level authorization schema: user branch assignments + grant branch scope.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-20

Adds the iam.user_branch_assignment table so a user can be explicitly assigned to
one or more branches within an organization, and adds a nullable branch_id to
iam.grant so grants can be branch-scoped. Existing grants keep branch_id NULL and
continue to resolve as organization-scoped (zero data change, no widened authority).

Also seeds iam:branches.assign and iam:branches.revoke, organization-scoped
permissions for managing branch assignments. These flow into ORG_ADMIN_PERMISSIONS
through the existing prefix-classification rule (non-platform codes are org-scoped).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000000e1",
        "iam:branches.assign",
        "Assign a user to a branch within the organization.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000e2",
        "iam:branches.revoke",
        "Revoke a user's branch assignment.",
    ),
)


def upgrade() -> None:
    # User <-> branch assignment within an organization.
    op.create_table(
        "user_branch_assignment",
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("granted_by_id", sa.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["iam.user.id"],
            name="fk_user_branch_assignment_user",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "org_id"],
            ["org.branch.id", "org.branch.organization_id"],
            name="fk_user_branch_assignment_branch_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_id"],
            ["iam.user.id"],
            name="fk_user_branch_assignment_granted_by",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_branch_assignment"),
        schema="iam",
    )
    op.create_index(
        "ix_user_branch_assignment_user_id",
        "user_branch_assignment",
        ["user_id"],
        schema="iam",
    )
    op.create_index(
        "ix_user_branch_assignment_branch_id",
        "user_branch_assignment",
        ["branch_id"],
        schema="iam",
    )
    op.create_index(
        "uq_user_branch_assignment_active",
        "user_branch_assignment",
        ["user_id", "branch_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        schema="iam",
    )

    # Branch scope on grants. NULL = organization-scoped (existing behavior).
    op.add_column(
        "grant",
        sa.Column("branch_id", sa.UUID(as_uuid=True), nullable=True),
        schema="iam",
    )
    op.create_foreign_key(
        "fk_grant_branch_org",
        "grant",
        "branch",
        ["branch_id", "org_id"],
        ["id", "organization_id"],
        source_schema="iam",
        referent_schema="org",
        ondelete="RESTRICT",
    )
    op.create_index("ix_grant_branch_id", "grant", ["branch_id"], schema="iam")
    op.create_index(
        "uq_grant_active_branch",
        "grant",
        ["branch_id", "role_id", "membership_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND branch_id IS NOT NULL"),
        schema="iam",
    )

    # Seed branch assignment permissions (organization-scoped).
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            stmt,
            {"id": identifier, "code": code, "module": "iam", "description": description},
        )


def downgrade() -> None:
    for _, code, _ in _PERMISSIONS:
        bind = op.get_bind()
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})

    op.drop_index("uq_grant_active_branch", table_name="grant", schema="iam")
    op.drop_index("ix_grant_branch_id", table_name="grant", schema="iam")
    op.drop_constraint("fk_grant_branch_org", "grant", schema="iam", type_="foreignkey")
    op.drop_column("grant", "branch_id", schema="iam")

    op.drop_index(
        "uq_user_branch_assignment_active", table_name="user_branch_assignment", schema="iam"
    )
    op.drop_index(
        "ix_user_branch_assignment_branch_id", table_name="user_branch_assignment", schema="iam"
    )
    op.drop_index(
        "ix_user_branch_assignment_user_id", table_name="user_branch_assignment", schema="iam"
    )
    op.drop_table("user_branch_assignment", schema="iam")
