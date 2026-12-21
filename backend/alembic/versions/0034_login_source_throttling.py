"""per-source login throttling

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-21

P11C-10: replace the globally-per-account failed-login lockout with a separate
per-source (account + source digest) throttle row so one client source cannot
lock a known account for every other source.

The legacy iam.user failed_login_count/locked_until columns stay in place
(expand-contract; not dropped) but become inert. Existing global locks are
cleared on upgrade so the old availability-denial state does not persist after
the switch. Downgrade drops the new table; cleared legacy counters cannot be
reconstructed.

SAFE FOR POPULATED DATABASES: only a new table is created and existing lock
state is reset. Single-schema IAM migration; no cross-module data changes.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "login_throttle",
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "failed_login_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", "source_hash", name="pk_login_throttle"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["iam.user.id"],
            name="fk_login_throttle_user",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "failed_login_count >= 0",
            name="ck_login_throttle_failed_login_count",
        ),
        sa.CheckConstraint(
            "source_hash ~ '^[0-9a-f]{64}$'",
            name="ck_login_throttle_source_hash_format",
        ),
        schema="iam",
    )
    op.execute(
        sa.text(
            "UPDATE iam.user "
            "SET failed_login_count = 0, locked_until = NULL "
            "WHERE failed_login_count <> 0 OR locked_until IS NOT NULL"
        )
    )


def downgrade() -> None:
    op.drop_table("login_throttle", schema="iam")
