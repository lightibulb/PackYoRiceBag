"""org permissions seed

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-04

Seeds organizational administration permissions.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pyrb.platform.ids import uuid7

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORG_PERMISSIONS = [
    ("org:organizations.read", "View organization details."),
    ("org:organizations.update", "Update organization profile."),
    ("org:branches.read", "List and view branches."),
    ("org:branches.create", "Create a new branch."),
    ("org:branches.update", "Update branch details."),
    ("org:branches.deactivate", "Deactivate a branch."),
    ("org:warehouses.read", "List and view warehouses."),
    ("org:warehouses.create", "Create a new warehouse."),
    ("org:warehouses.update", "Update warehouse details."),
    ("org:warehouses.deactivate", "Deactivate a warehouse."),
]


def upgrade() -> None:
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) "
        "ON CONFLICT (code) DO NOTHING"
    )
    for code, description in ORG_PERMISSIONS:
        bind.execute(
            stmt,
            {
                "id": uuid7(),
                "code": code,
                "module": "org",
                "description": description,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    for code, _ in ORG_PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
