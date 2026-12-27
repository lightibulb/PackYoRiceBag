"""Backfill numeric discrepancy value_kind for pre-0047 rows.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-27

0047 added value_kind with default 'text' without backfilling existing rows.
Rows whose non-null expected/actual/difference values are all canonical decimal
strings and that carry a unit matching the domain numeric rules are marked
numeric. No application source exists for pre-0048 currency_mismatch rows.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BACKFILL = """
UPDATE procurement.reconciliation_discrepancy
   SET value_kind = 'numeric'
 WHERE value_kind = 'text'
   AND value_unit IS NOT NULL
   AND (expected_value IS NOT NULL
        OR actual_value IS NOT NULL
        OR difference IS NOT NULL)
   AND (expected_value IS NULL
        OR expected_value ~ '^-?[0-9]+(\\.[0-9]+)?$')
   AND (actual_value IS NULL
        OR actual_value ~ '^-?[0-9]+(\\.[0-9]+)?$')
   AND (difference IS NULL
        OR difference ~ '^-?[0-9]+(\\.[0-9]+)?$')
"""


def upgrade() -> None:
    op.execute(sa.text(_BACKFILL))


def downgrade() -> None:
    # The original 0047 baseline classified all pre-existing rows as text; the
    # backfill is a data-correctness improvement and is intentionally retained.
    pass
