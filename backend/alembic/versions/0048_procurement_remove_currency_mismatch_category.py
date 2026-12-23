"""remove unsupported currency mismatch discrepancy category (P3.5-V7)

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-23

Purchase receipts carry no currency and P3.1 enforces contract/PO currency
consistency, so a currency mismatch cannot arise from actual source data. The
unused category is removed from the discrepancy vocabulary.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DROP_OLD = """
ALTER TABLE procurement.reconciliation_discrepancy
    DROP CONSTRAINT ck_reconciliation_discrepancy_type_allowed
"""

_ADD_NEW = """
ALTER TABLE procurement.reconciliation_discrepancy
    ADD CONSTRAINT ck_reconciliation_discrepancy_type_allowed
    CHECK (discrepancy_type IN (
        'under_receipt',
        'over_receipt',
        'over_receipt_within_tolerance',
        'contract_price_mismatch',
        'quality_receipt_mismatch',
        'source_evidence_invalid',
        'supplier_mismatch',
        'product_mismatch',
        'receipt_inventory_mismatch',
        'unit_conversion_invalid',
        'missing_source_evidence',
        'reversed_receipt_excluded',
        'duplicate_deduction',
        'calculation_inconsistency',
        'receipt_line_mismatch'
    ))
"""

_DROP_NEW = """
ALTER TABLE procurement.reconciliation_discrepancy
    DROP CONSTRAINT ck_reconciliation_discrepancy_type_allowed
"""

_RESTORE_OLD = """
ALTER TABLE procurement.reconciliation_discrepancy
    ADD CONSTRAINT ck_reconciliation_discrepancy_type_allowed
    CHECK (discrepancy_type IN (
        'under_receipt',
        'over_receipt',
        'over_receipt_within_tolerance',
        'contract_price_mismatch',
        'quality_receipt_mismatch',
        'source_evidence_invalid',
        'supplier_mismatch',
        'product_mismatch',
        'currency_mismatch',
        'receipt_inventory_mismatch',
        'unit_conversion_invalid',
        'missing_source_evidence',
        'reversed_receipt_excluded',
        'duplicate_deduction',
        'calculation_inconsistency',
        'receipt_line_mismatch'
    ))
"""


def upgrade() -> None:
    op.execute(sa.text(_DROP_OLD))
    op.execute(sa.text(_ADD_NEW))


def downgrade() -> None:
    op.execute(sa.text(_DROP_NEW))
    op.execute(sa.text(_RESTORE_OLD))
