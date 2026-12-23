"""upstream-correction discrepancy resolution guard (P3.5-V1)

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-23

Discrepancies caused by invalid/mismatched upstream evidence cannot be cleared
by exception resolution; the owning module must correct the contract, receipt,
quality decision, or ticket evidence and the reconciliation recalculated.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION
    procurement.reconciliation_discrepancy_resolution_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'resolved'
       AND OLD.status = 'open'
       AND OLD.discrepancy_type IN (
           'source_evidence_invalid',
           'quality_receipt_mismatch',
           'receipt_inventory_mismatch',
           'missing_source_evidence',
           'duplicate_deduction',
           'calculation_inconsistency',
           'receipt_line_mismatch',
           'supplier_mismatch',
           'product_mismatch',
           'currency_mismatch',
           'unit_conversion_invalid',
           'contract_price_mismatch'
       ) THEN
        RAISE EXCEPTION 'procurement.discrepancy_requires_upstream_correction'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_TRIGGER = """
CREATE TRIGGER trg_reconciliation_discrepancy_resolution_guard
BEFORE UPDATE OF status
ON procurement.reconciliation_discrepancy
FOR EACH ROW
EXECUTE FUNCTION
    procurement.reconciliation_discrepancy_resolution_guard();
"""

_DROP_TRIGGER = """
DROP TRIGGER IF EXISTS trg_reconciliation_discrepancy_resolution_guard
    ON procurement.reconciliation_discrepancy;
"""

_DROP_FUNCTION = """
DROP FUNCTION IF EXISTS
    procurement.reconciliation_discrepancy_resolution_guard();
"""


def upgrade() -> None:
    op.execute(sa.text(_GUARD_FUNCTION))
    op.execute(sa.text(_TRIGGER))


def downgrade() -> None:
    op.execute(sa.text(_DROP_TRIGGER))
    op.execute(sa.text(_DROP_FUNCTION))
