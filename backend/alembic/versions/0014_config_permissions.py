"""config permissions seed

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-06

Seeds configuration-read/update capabilities. System-config permissions follow
decision D12 and reuse the iam:platform.* prefix recognized by
is_platform_code() so the existing platform-authorization machinery enforces
them without a parallel framework.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000000d1",
        "iam:platform.system_config.read",
        "Read platform-level configuration values.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000d2",
        "iam:platform.system_config.update",
        "Update platform-level configuration values.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000d3",
        "config:organization.read",
        "Read organization configuration.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000d4",
        "config:organization.update",
        "Update organization configuration.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000d5",
        "config:branch.read",
        "Read branch configuration.",
    ),
    (
        "01936f00-0000-7000-8000-0000000000d6",
        "config:branch.update",
        "Update branch configuration.",
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, description in _PERMISSIONS:
        module = "iam" if code.startswith("iam:") else "config"
        bind.execute(
            stmt,
            {"id": identifier, "code": code, "module": module, "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
