"""platform role revoke capability

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-07

Batch A2. Platform authority must be revocable ONLY by a platform actor. Frozen
literal seed: no runtime catalogue import, no runtime id generator (R6 discipline).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEED = (
    "01936f00-0000-7000-8000-0000000000e1",
    "iam:platform.roles.revoke",
    "iam",
    "Revoke a platform role grant. Platform authority only.",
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
