"""P3.2-P3.4 branch-scoped reference foreign keys and line guards.

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-27

Adds composite organization+branch foreign keys for branch-scoped parents that
previously had only organization-scoped FKs, plus line-reference branch guards
where the line table itself has no branch_id column.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UNIQUES = """
ALTER TABLE procurement.contract
    ADD CONSTRAINT uq_contract_branch_id
    UNIQUE (organization_id, branch_id, id);

ALTER TABLE procurement.purchase_order
    ADD CONSTRAINT uq_purchase_order_branch_id
    UNIQUE (organization_id, branch_id, id);

ALTER TABLE inventory.lot
    ADD CONSTRAINT uq_lot_branch_id
    UNIQUE (organization_id, branch_id, id);

ALTER TABLE inventory.stock_transaction
    ADD CONSTRAINT uq_stock_transaction_branch_id
    UNIQUE (organization_id, branch_id, id);

ALTER TABLE inventory.stock_movement
    ADD CONSTRAINT uq_stock_movement_branch_id
    UNIQUE (organization_id, branch_id, id);
"""

_FOREIGN_KEYS = """
ALTER TABLE procurement.gate_entry
    ADD CONSTRAINT fk_gate_entry_contract_branch
    FOREIGN KEY (organization_id, branch_id, contract_id)
    REFERENCES procurement.contract (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.gate_entry
    ADD CONSTRAINT fk_gate_entry_purchase_order_branch
    FOREIGN KEY (organization_id, branch_id, purchase_order_id)
    REFERENCES procurement.purchase_order (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.quality_inspection
    ADD CONSTRAINT fk_quality_inspection_contract_branch
    FOREIGN KEY (organization_id, branch_id, contract_id)
    REFERENCES procurement.contract (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.quality_inspection
    ADD CONSTRAINT fk_quality_inspection_purchase_order_branch
    FOREIGN KEY (organization_id, branch_id, purchase_order_id)
    REFERENCES procurement.purchase_order (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_contract_branch
    FOREIGN KEY (organization_id, branch_id, contract_id)
    REFERENCES procurement.contract (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_purchase_order_branch
    FOREIGN KEY (organization_id, branch_id, purchase_order_id)
    REFERENCES procurement.purchase_order (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_lot_branch
    FOREIGN KEY (organization_id, branch_id, lot_id)
    REFERENCES inventory.lot (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_inventory_transaction_branch
    FOREIGN KEY (organization_id, branch_id, inventory_transaction_id)
    REFERENCES inventory.stock_transaction (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_inventory_movement_branch
    FOREIGN KEY (organization_id, branch_id, inventory_movement_id)
    REFERENCES inventory.stock_movement (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_reversal_transaction_branch
    FOREIGN KEY (organization_id, branch_id, reversal_transaction_id)
    REFERENCES inventory.stock_transaction (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE procurement.purchase_receipt
    ADD CONSTRAINT fk_purchase_receipt_reversal_movement_branch
    FOREIGN KEY (organization_id, branch_id, reversal_movement_id)
    REFERENCES inventory.stock_movement (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE inventory.stock_transaction
    ADD CONSTRAINT fk_stock_transaction_reversal_branch
    FOREIGN KEY (organization_id, branch_id, reversal_of_transaction_id)
    REFERENCES inventory.stock_transaction (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE inventory.stock_movement
    ADD CONSTRAINT fk_stock_movement_transaction_branch
    FOREIGN KEY (organization_id, branch_id, transaction_id)
    REFERENCES inventory.stock_transaction (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE inventory.stock_movement
    ADD CONSTRAINT fk_stock_movement_lot_branch
    FOREIGN KEY (organization_id, branch_id, lot_id)
    REFERENCES inventory.lot (organization_id, branch_id, id)
    ON DELETE RESTRICT;

ALTER TABLE inventory.stock_balance
    ADD CONSTRAINT fk_stock_balance_lot_branch
    FOREIGN KEY (organization_id, branch_id, lot_id)
    REFERENCES inventory.lot (organization_id, branch_id, id)
    ON DELETE RESTRICT;
"""

_GATE_LINE_GUARD = """
CREATE OR REPLACE FUNCTION procurement.gate_entry_line_branch_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    line_branch UUID;
BEGIN
    IF NEW.purchase_order_line_id IS NOT NULL THEN
        SELECT po.branch_id
          INTO line_branch
          FROM procurement.purchase_order_line l
          JOIN procurement.purchase_order po
            ON po.organization_id = l.organization_id
           AND po.id = l.purchase_order_id
         WHERE l.organization_id = NEW.organization_id
           AND l.id = NEW.purchase_order_line_id;
        IF NOT FOUND OR line_branch IS DISTINCT FROM NEW.branch_id THEN
            RAISE EXCEPTION 'procurement.gate_entry_line_branch_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

_QUALITY_LINE_GUARD = """
CREATE OR REPLACE FUNCTION procurement.quality_inspection_line_branch_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    line_branch UUID;
BEGIN
    IF NEW.purchase_order_line_id IS NOT NULL THEN
        SELECT po.branch_id
          INTO line_branch
          FROM procurement.purchase_order_line l
          JOIN procurement.purchase_order po
            ON po.organization_id = l.organization_id
           AND po.id = l.purchase_order_id
         WHERE l.organization_id = NEW.organization_id
           AND l.id = NEW.purchase_order_line_id;
        IF NOT FOUND OR line_branch IS DISTINCT FROM NEW.branch_id THEN
            RAISE EXCEPTION 'procurement.quality_inspection_line_branch_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

_RECEIPT_LINE_GUARD = """
CREATE OR REPLACE FUNCTION procurement.purchase_receipt_line_branch_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target_branch UUID;
BEGIN
    IF NEW.purchase_order_line_id IS NOT NULL THEN
        SELECT po.branch_id
          INTO target_branch
          FROM procurement.purchase_order_line l
          JOIN procurement.purchase_order po
            ON po.organization_id = l.organization_id
           AND po.id = l.purchase_order_id
         WHERE l.organization_id = NEW.organization_id
           AND l.id = NEW.purchase_order_line_id;
        IF NOT FOUND OR target_branch IS DISTINCT FROM NEW.branch_id THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_line_branch_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.contract_line_id IS NOT NULL THEN
        SELECT c.branch_id
          INTO target_branch
          FROM procurement.contract_line l
          JOIN procurement.contract c
            ON c.organization_id = l.organization_id
           AND c.id = l.contract_id
         WHERE l.organization_id = NEW.organization_id
           AND l.id = NEW.contract_line_id;
        IF NOT FOUND OR target_branch IS DISTINCT FROM NEW.branch_id THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_line_branch_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

_TRIGGERS = """
CREATE TRIGGER trg_gate_entry_line_branch_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, purchase_order_line_id
ON procurement.gate_entry
FOR EACH ROW EXECUTE FUNCTION procurement.gate_entry_line_branch_guard();

CREATE TRIGGER trg_quality_inspection_line_branch_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, purchase_order_line_id
ON procurement.quality_inspection
FOR EACH ROW EXECUTE FUNCTION procurement.quality_inspection_line_branch_guard();

CREATE TRIGGER trg_purchase_receipt_line_branch_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, purchase_order_line_id,
    contract_line_id
ON procurement.purchase_receipt
FOR EACH ROW EXECUTE FUNCTION procurement.purchase_receipt_line_branch_guard();
"""

_DROP_TRIGGERS_AND_FUNCTIONS = """
DROP TRIGGER IF EXISTS trg_purchase_receipt_line_branch_guard
    ON procurement.purchase_receipt;
DROP TRIGGER IF EXISTS trg_quality_inspection_line_branch_guard
    ON procurement.quality_inspection;
DROP TRIGGER IF EXISTS trg_gate_entry_line_branch_guard
    ON procurement.gate_entry;
DROP FUNCTION IF EXISTS procurement.purchase_receipt_line_branch_guard();
DROP FUNCTION IF EXISTS procurement.quality_inspection_line_branch_guard();
DROP FUNCTION IF EXISTS procurement.gate_entry_line_branch_guard();
"""

_DROP_FOREIGN_KEYS = """
ALTER TABLE inventory.stock_balance
    DROP CONSTRAINT IF EXISTS fk_stock_balance_lot_branch;
ALTER TABLE inventory.stock_movement
    DROP CONSTRAINT IF EXISTS fk_stock_movement_lot_branch;
ALTER TABLE inventory.stock_movement
    DROP CONSTRAINT IF EXISTS fk_stock_movement_transaction_branch;
ALTER TABLE inventory.stock_transaction
    DROP CONSTRAINT IF EXISTS fk_stock_transaction_reversal_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_reversal_movement_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_reversal_transaction_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_inventory_movement_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_inventory_transaction_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_lot_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_purchase_order_branch;
ALTER TABLE procurement.purchase_receipt
    DROP CONSTRAINT IF EXISTS fk_purchase_receipt_contract_branch;
ALTER TABLE procurement.quality_inspection
    DROP CONSTRAINT IF EXISTS fk_quality_inspection_purchase_order_branch;
ALTER TABLE procurement.quality_inspection
    DROP CONSTRAINT IF EXISTS fk_quality_inspection_contract_branch;
ALTER TABLE procurement.gate_entry
    DROP CONSTRAINT IF EXISTS fk_gate_entry_purchase_order_branch;
ALTER TABLE procurement.gate_entry
    DROP CONSTRAINT IF EXISTS fk_gate_entry_contract_branch;
"""

_DROP_UNIQUES = """
ALTER TABLE inventory.stock_movement
    DROP CONSTRAINT IF EXISTS uq_stock_movement_branch_id;
ALTER TABLE inventory.stock_transaction
    DROP CONSTRAINT IF EXISTS uq_stock_transaction_branch_id;
ALTER TABLE inventory.lot
    DROP CONSTRAINT IF EXISTS uq_lot_branch_id;
ALTER TABLE procurement.purchase_order
    DROP CONSTRAINT IF EXISTS uq_purchase_order_branch_id;
ALTER TABLE procurement.contract
    DROP CONSTRAINT IF EXISTS uq_contract_branch_id;
"""


def upgrade() -> None:
    op.execute(sa.text(_UNIQUES))
    op.execute(sa.text(_FOREIGN_KEYS))
    op.execute(sa.text(_GATE_LINE_GUARD))
    op.execute(sa.text(_QUALITY_LINE_GUARD))
    op.execute(sa.text(_RECEIPT_LINE_GUARD))
    op.execute(sa.text(_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP_TRIGGERS_AND_FUNCTIONS))
    op.execute(sa.text(_DROP_FOREIGN_KEYS))
    op.execute(sa.text(_DROP_UNIQUES))
