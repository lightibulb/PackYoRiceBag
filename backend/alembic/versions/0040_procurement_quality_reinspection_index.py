"""allow pre-finalization reinspection replacement draft beside evaluated source (P3.3)

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-23

The active-inspection uniqueness index only needs to prevent multiple
in-progress inspections (draft/sampling/ready). Evaluated and pending-review
sources are superseded atomically when a reinspection replacement draft is
created, so they must not conflict with that replacement insert.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DROP_INDEX = "DROP INDEX procurement.uq_quality_inspection_one_active_ticket"

_CREATE_INDEX = """
CREATE UNIQUE INDEX uq_quality_inspection_one_active_ticket
    ON procurement.quality_inspection (organization_id, weighbridge_ticket_id)
    WHERE status IN ('draft','sampling','ready_for_evaluation')
"""

_DROP_INDEX_0040 = "DROP INDEX procurement.uq_quality_inspection_one_active_ticket"

_RESTORE_INDEX = """
CREATE UNIQUE INDEX uq_quality_inspection_one_active_ticket
    ON procurement.quality_inspection (organization_id, weighbridge_ticket_id)
    WHERE status IN ('draft','sampling','ready_for_evaluation',
                     'evaluated','pending_review')
"""


def upgrade() -> None:
    op.execute(sa.text(_DROP_INDEX))
    op.execute(sa.text(_CREATE_INDEX))


def downgrade() -> None:
    op.execute(sa.text(_DROP_INDEX_0040))
    op.execute(sa.text(_RESTORE_INDEX))
