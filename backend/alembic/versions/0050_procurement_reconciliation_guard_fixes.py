"""P3.5 reconciliation approval ownership and discrepancy INSERT guards.

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-27

1. An approved reconciliation may only reference an approved_calculation_id
   belonging to the same reconciliation.
2. Upstream-correction discrepancy types cannot be inserted already resolved;
   the existing 0046 guard only checked UPDATE OF status.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_APPROVED_CALC_GUARD = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_approval_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.approved_calculation_id IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
             FROM procurement.reconciliation_calculation c
            WHERE c.organization_id = NEW.organization_id
              AND c.id = NEW.approved_calculation_id
              AND c.reconciliation_id = NEW.id
       ) THEN
        RAISE EXCEPTION 'procurement.reconciliation_approval_calculation_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_APPROVED_CALC_TRIGGER = """
CREATE TRIGGER trg_reconciliation_approval_guard
BEFORE INSERT OR UPDATE OF status, approved_calculation_id, organization_id
ON procurement.reconciliation
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_approval_guard();
"""

_DISCREPANCY_RESOLUTION_GUARD = """
CREATE OR REPLACE FUNCTION
    procurement.reconciliation_discrepancy_resolution_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status = 'resolved'
           AND NEW.discrepancy_type IN (
               'source_evidence_invalid',
               'quality_receipt_mismatch',
               'receipt_inventory_mismatch',
               'missing_source_evidence',
               'duplicate_deduction',
               'calculation_inconsistency',
               'receipt_line_mismatch',
               'supplier_mismatch',
               'product_mismatch',
               'unit_conversion_invalid',
               'contract_price_mismatch'
           ) THEN
            RAISE EXCEPTION 'procurement.discrepancy_requires_upstream_correction'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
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

_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_reconciliation_discrepancy_resolution_guard
    ON procurement.reconciliation_discrepancy;
CREATE TRIGGER trg_reconciliation_discrepancy_resolution_guard
BEFORE INSERT OR UPDATE OF status
ON procurement.reconciliation_discrepancy
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_discrepancy_resolution_guard();
"""

_DROP_NEW = """
DROP TRIGGER IF EXISTS trg_reconciliation_discrepancy_resolution_guard
    ON procurement.reconciliation_discrepancy;
DROP TRIGGER IF EXISTS trg_reconciliation_approval_guard
    ON procurement.reconciliation;
DROP FUNCTION IF EXISTS procurement.reconciliation_approval_guard();
"""

_RESTORE_0046_FUNCTION = """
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

_RESTORE_0046_TRIGGER = """
CREATE TRIGGER trg_reconciliation_discrepancy_resolution_guard
BEFORE UPDATE OF status
ON procurement.reconciliation_discrepancy
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_discrepancy_resolution_guard();
"""


def upgrade() -> None:
    op.execute(sa.text(_APPROVED_CALC_GUARD))
    op.execute(sa.text(_APPROVED_CALC_TRIGGER))
    op.execute(sa.text(_DISCREPANCY_RESOLUTION_GUARD))
    op.execute(sa.text(_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP_NEW))
    op.execute(sa.text(_RESTORE_0046_FUNCTION))
    op.execute(sa.text(_RESTORE_0046_TRIGGER))
