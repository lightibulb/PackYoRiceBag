"""user lockout columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03

Hand-review is mandatory (P0.3 D12). Additive, reversible, expand-contract safe.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column(
            "failed_login_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        schema="iam",
    )
    op.add_column(
        "user",
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        schema="iam",
    )


def downgrade() -> None:
    op.drop_column("user", "locked_until", schema="iam")
    op.drop_column("user", "failed_login_count", schema="iam")
