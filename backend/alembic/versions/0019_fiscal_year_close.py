"""fiscal year close capability

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-07

Batch G2. Frozen literal seed (R6 discipline): no runtime catalogue import,
no runtime id generator.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEED = (
    "01936f00-0000-7000-8000-0000000000c8",
    "fiscal:years.close",
    "fiscal",
    "Close a fiscal year.",
)


def upgrade() -> None:
    identifier, code, module, description = _SEED
    op.get_bind().execute(
        sa.text(
            "INSERT INTO iam.permission (id, code, module, description) "
            "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
        ),
        {"id": identifier, "code": code, "module": module, "description": description},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": _SEED[1]}
    )
