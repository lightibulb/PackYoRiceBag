"""platform role scope and platform capability seed

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04

ADR-020. Additive and reversible. Migration 0003 is MERGED and must not be edited
(ADR-DB-011, P0.2 D13), so the platform capability is introduced here instead.

Seed data is FROZEN inside this file: no import of the runtime permission catalogue
and no import of the runtime id generator. Replaying this revision always produces
the same rows (audit finding R6 pattern).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen RFC 9562 version-7 shaped constants. Fixed so replay is deterministic.
_PLATFORM_SEED: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000000a1",
        "iam:platform.users.deactivate",
        "Deactivate a global user account across every organization.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000a2",
        "iam:platform.users.activate",
        "Reactivate a global user account across every organization.",
    ),
)


def upgrade() -> None:
    op.add_column(
        "role",
        sa.Column("is_platform", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        schema="iam",
    )
    op.create_check_constraint(
        "ck_role_platform_scope",
        "role",
        "NOT is_platform OR org_id IS NULL",
        schema="iam",
    )
    op.create_check_constraint(
        "ck_role_platform_system",
        "role",
        "NOT is_platform OR is_system",
        schema="iam",
    )

    bind = op.get_bind()
    statement = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) "
        "ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, description in _PLATFORM_SEED:
        bind.execute(
            statement,
            {
                "id": identifier,
                "code": code,
                "module": code.split(":", 1)[0],
                "description": description,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT on fk_role_permission_permission blocks this while platform roles
    # still reference the capability. That is intentional: remove grants first.
    for _, code, _ in _PLATFORM_SEED:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.drop_constraint("ck_role_platform_system", "role", schema="iam", type_="check")
    op.drop_constraint("ck_role_platform_scope", "role", schema="iam", type_="check")
    op.drop_column("role", "is_platform", schema="iam")
