"""fix constraint naming convention (RETIRED)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-08

RETIRED. Migration 0022 performs the constraint-name normalization this revision
originally attempted. Both upgrade and downgrade are intentional no-ops.

Why keep the file at all: databases that already recorded 0021 in alembic_version
must still find a revision to walk through. Deleting it would break their history.
Doing the renames here as well would collide with 0022 in the downgrade chain,
because both would try to reverse the same renames.

The real work lives in 0022_normalize_constraint_names.py.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No-op. Superseded by 0022."""


def downgrade() -> None:
    """No-op. 0022.downgrade already reverses the normalization."""
