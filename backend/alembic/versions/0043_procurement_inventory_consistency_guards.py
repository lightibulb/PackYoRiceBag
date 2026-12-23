"""destination/branch and owner/custody database guards (P3.4-V4)

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-23

Adds database-level integrity guards beyond the application checks:

- purchase receipt destination warehouse must match the storage location's
  warehouse and both must belong to the receipt branch;
- inventory movement/balance location's warehouse must belong to the row branch;
- inventory movement/balance owner/custody consistency mirrors inventory.lot.

Existing rows created by P3.4 satisfy these invariants; no data rewrite occurs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MOVEMENT_OWNER_CHECK = """
ALTER TABLE inventory.stock_movement
    ADD CONSTRAINT ck_stock_movement_owner_consistency
    CHECK ((custody_class = 'owned' AND owner_party_id IS NULL) OR
           (custody_class <> 'owned' AND owner_party_id IS NOT NULL))
"""

_BALANCE_OWNER_CHECK = """
ALTER TABLE inventory.stock_balance
    ADD CONSTRAINT ck_stock_balance_owner_consistency
    CHECK ((custody_class = 'owned' AND owner_party_id IS NULL) OR
           (custody_class <> 'owned' AND owner_party_id IS NOT NULL))
"""

_GUARD_FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION procurement.purchase_receipt_destination_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    warehouse_branch UUID;
    location_warehouse UUID;
BEGIN
    SELECT branch_id INTO warehouse_branch
      FROM org.warehouse
     WHERE organization_id = NEW.organization_id
       AND id = NEW.warehouse_id;
    SELECT warehouse_id INTO location_warehouse
      FROM org.storage_location
     WHERE organization_id = NEW.organization_id
       AND id = NEW.location_id;
    IF warehouse_branch IS NULL
       OR location_warehouse IS NULL
       OR location_warehouse IS DISTINCT FROM NEW.warehouse_id
       OR warehouse_branch IS DISTINCT FROM NEW.branch_id THEN
        RAISE EXCEPTION 'procurement.purchase_receipt_destination_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION inventory.stock_location_branch_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    location_branch UUID;
BEGIN
    SELECT w.branch_id INTO location_branch
      FROM org.storage_location l
      JOIN org.warehouse w
        ON w.organization_id = l.organization_id
       AND w.id = l.warehouse_id
     WHERE l.organization_id = NEW.organization_id
       AND l.id = NEW.location_id;
    IF location_branch IS NULL
       OR location_branch IS DISTINCT FROM NEW.branch_id THEN
        RAISE EXCEPTION 'inventory.stock_location_branch_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_GUARD_TRIGGERS = """
CREATE TRIGGER trg_purchase_receipt_destination_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, warehouse_id, location_id
ON procurement.purchase_receipt
FOR EACH ROW EXECUTE FUNCTION procurement.purchase_receipt_destination_guard();

CREATE TRIGGER trg_stock_movement_location_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, location_id
ON inventory.stock_movement
FOR EACH ROW EXECUTE FUNCTION inventory.stock_location_branch_guard();

CREATE TRIGGER trg_stock_balance_location_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, location_id
ON inventory.stock_balance
FOR EACH ROW EXECUTE FUNCTION inventory.stock_location_branch_guard();
"""

_DROP_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_purchase_receipt_destination_guard
    ON procurement.purchase_receipt;
DROP TRIGGER IF EXISTS trg_stock_movement_location_guard
    ON inventory.stock_movement;
DROP TRIGGER IF EXISTS trg_stock_balance_location_guard
    ON inventory.stock_balance;
"""

_DROP_FUNCTIONS = """
DROP FUNCTION IF EXISTS procurement.purchase_receipt_destination_guard();
DROP FUNCTION IF EXISTS inventory.stock_location_branch_guard();
"""

_DROP_CHECKS = """
ALTER TABLE inventory.stock_movement
    DROP CONSTRAINT IF EXISTS ck_stock_movement_owner_consistency;
ALTER TABLE inventory.stock_balance
    DROP CONSTRAINT IF EXISTS ck_stock_balance_owner_consistency;
"""


def upgrade() -> None:
    op.execute(sa.text(_MOVEMENT_OWNER_CHECK))
    op.execute(sa.text(_BALANCE_OWNER_CHECK))
    op.execute(sa.text(_GUARD_FUNCTIONS))
    op.execute(sa.text(_GUARD_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP_TRIGGERS))
    op.execute(sa.text(_DROP_FUNCTIONS))
    op.execute(sa.text(_DROP_CHECKS))
