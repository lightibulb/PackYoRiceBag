"""one active purchase receipt per gate entry (P3.4-V1)

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-23

A gate entry represents one physical visit. Ticket void/replacement must not
allow a second active receipt (and therefore a second inventory posting) for
the same visit while an existing receipt is still active. Reversed or cancelled
receipts are terminal and release the gate for a corrected receipt.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CREATE_INDEX = """
CREATE UNIQUE INDEX uq_purchase_receipt_active_gate
    ON procurement.purchase_receipt (organization_id, gate_entry_id)
    WHERE status IN ('draft','posted')
"""

_DROP_INDEX = "DROP INDEX procurement.uq_purchase_receipt_active_gate"


def upgrade() -> None:
    op.execute(sa.text(_CREATE_INDEX))


def downgrade() -> None:
    op.execute(sa.text(_DROP_INDEX))
