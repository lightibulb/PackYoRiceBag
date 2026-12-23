"""split reconciliation live/approved scope uniqueness (P3.5)

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-23

Allows an approved reconciliation to be superseded by a new draft without
weakening one-live-reconciliation or one-currently-approved-reconciliation per
commitment scope. The prior approved calculation snapshot is preserved.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DROP = """
DROP INDEX procurement.uq_reconciliation_active_po;
DROP INDEX procurement.uq_reconciliation_active_contract;
"""

_LIVE_AND_APPROVED = """
CREATE UNIQUE INDEX uq_reconciliation_live_po
    ON procurement.reconciliation (organization_id, purchase_order_id)
    WHERE scope_type = 'purchase_order'
      AND status IN ('draft','calculated');

CREATE UNIQUE INDEX uq_reconciliation_live_contract
    ON procurement.reconciliation (organization_id, contract_id)
    WHERE scope_type = 'contract'
      AND status IN ('draft','calculated');

CREATE UNIQUE INDEX uq_reconciliation_approved_po
    ON procurement.reconciliation (organization_id, purchase_order_id)
    WHERE scope_type = 'purchase_order' AND status = 'approved';

CREATE UNIQUE INDEX uq_reconciliation_approved_contract
    ON procurement.reconciliation (organization_id, contract_id)
    WHERE scope_type = 'contract' AND status = 'approved';
"""

_RESTORE = """
DROP INDEX procurement.uq_reconciliation_approved_po;
DROP INDEX procurement.uq_reconciliation_approved_contract;
DROP INDEX procurement.uq_reconciliation_live_po;
DROP INDEX procurement.uq_reconciliation_live_contract;
"""

_RESTORE_ACTIVE = """
CREATE UNIQUE INDEX uq_reconciliation_active_po
    ON procurement.reconciliation (organization_id, purchase_order_id)
    WHERE scope_type = 'purchase_order'
      AND status IN ('draft','calculated','approved');

CREATE UNIQUE INDEX uq_reconciliation_active_contract
    ON procurement.reconciliation (organization_id, contract_id)
    WHERE scope_type = 'contract'
      AND status IN ('draft','calculated','approved');
"""


def upgrade() -> None:
    op.execute(sa.text(_DROP))
    op.execute(sa.text(_LIVE_AND_APPROVED))


def downgrade() -> None:
    op.execute(sa.text(_RESTORE))
    op.execute(sa.text(_RESTORE_ACTIVE))
