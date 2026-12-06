"""audit read permission seed

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05

Seeds the organization-scoped audit read capability. Seed data is FROZEN inside this
file (literal id + code): no runtime permission-catalogue import, no runtime id
generator (R6 discipline for a new revision).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEED: tuple[tuple[str, str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000000b1",
        "audit:events.read",
        "audit",
        "Read audit events for the actor's organization.",
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) "
        "ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, module, description in _SEED:
        bind.execute(
            stmt,
            {"id": identifier, "code": code, "module": module, "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _, _ in _SEED:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
