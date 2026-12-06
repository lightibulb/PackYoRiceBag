"""fiscal calendar schema

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06

P1.5 decisions D1-D5. Half-open date intervals [start_date, end_date).
No separate calendar entity: fiscal_year belongs directly to organization.
Overlap prevention uses parent-row locking in the application layer (D4), so no
btree_gist extension and no exclusion constraint are introduced here.

Trigger tg_fiscal_period_immutable enforces:
  - organization_id and fiscal_year_id are ALWAYS immutable;
  - start_date, end_date, sequence, label are immutable once status is closed.
Status transitions themselves remain permitted so reopening is possible.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_IMMUTABLE_FN = """
CREATE FUNCTION fiscal.fn_period_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'fiscal.period_organization_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.fiscal_year_id IS DISTINCT FROM OLD.fiscal_year_id THEN
        RAISE EXCEPTION 'fiscal.period_year_immutable' USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'closed' THEN
        IF NEW.start_date IS DISTINCT FROM OLD.start_date
           OR NEW.end_date IS DISTINCT FROM OLD.end_date
           OR NEW.sequence IS DISTINCT FROM OLD.sequence
           OR NEW.label IS DISTINCT FROM OLD.label THEN
            RAISE EXCEPTION 'fiscal.closed_period_immutable' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS fiscal")

    op.create_table(
        "fiscal_year",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_fiscal_year"),
        sa.UniqueConstraint("organization_id", "label", name="uq_fiscal_year_org_label"),
        sa.UniqueConstraint("organization_id", "id", name="uq_fiscal_year_org_id"),
        sa.CheckConstraint("start_date < end_date", name="ck_fiscal_year_start_before_end"),
        sa.CheckConstraint("status IN ('active','closed')", name="ck_fiscal_year_status_allowed"),
        sa.CheckConstraint("length(label) > 0", name="ck_fiscal_year_label_not_empty"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_fiscal_year_organization",
            ondelete="RESTRICT",
        ),
        schema="fiscal",
    )
    op.create_index(
        "ix_fiscal_year_organization_id", "fiscal_year", ["organization_id"], schema="fiscal"
    )
    op.create_index(
        "ix_fiscal_year_org_dates",
        "fiscal_year",
        ["organization_id", "start_date", "end_date"],
        schema="fiscal",
    )

    op.create_table(
        "fiscal_period",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fiscal_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("period_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reopen_reason", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_fiscal_period"),
        sa.UniqueConstraint("fiscal_year_id", "sequence", name="uq_fiscal_period_year_sequence"),
        sa.UniqueConstraint("fiscal_year_id", "label", name="uq_fiscal_period_year_label"),
        sa.CheckConstraint("start_date < end_date", name="ck_fiscal_period_start_before_end"),
        sa.CheckConstraint("sequence >= 1", name="ck_fiscal_period_sequence_positive"),
        sa.CheckConstraint("status IN ('open','closed')", name="ck_fiscal_period_status_allowed"),
        sa.CheckConstraint(
            "period_type IN ('monthly','quarterly','annual','custom')",
            name="ck_fiscal_period_period_type_allowed",
        ),
        sa.CheckConstraint("length(label) > 0", name="ck_fiscal_period_label_not_empty"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_fiscal_period_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "fiscal_year_id"],
            ["fiscal.fiscal_year.organization_id", "fiscal.fiscal_year.id"],
            name="fk_fiscal_period_year_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["closed_by_id"],
            ["iam.user.id"],
            name="fk_fiscal_period_closed_by",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reopened_by_id"],
            ["iam.user.id"],
            name="fk_fiscal_period_reopened_by",
            ondelete="RESTRICT",
        ),
        schema="fiscal",
    )
    op.create_index(
        "ix_fiscal_period_fiscal_year_id", "fiscal_period", ["fiscal_year_id"], schema="fiscal"
    )
    op.create_index(
        "ix_fiscal_period_org_dates",
        "fiscal_period",
        ["organization_id", "start_date", "end_date"],
        schema="fiscal",
    )

    op.execute(_IMMUTABLE_FN)
    op.execute(
        "CREATE TRIGGER tg_fiscal_period_immutable BEFORE UPDATE ON fiscal.fiscal_period "
        "FOR EACH ROW EXECUTE FUNCTION fiscal.fn_period_immutable()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tg_fiscal_period_immutable ON fiscal.fiscal_period")
    op.execute("DROP FUNCTION IF EXISTS fiscal.fn_period_immutable()")
    op.drop_table("fiscal_period", schema="fiscal")
    op.drop_table("fiscal_year", schema="fiscal")
    op.execute("DROP SCHEMA IF EXISTS fiscal")
