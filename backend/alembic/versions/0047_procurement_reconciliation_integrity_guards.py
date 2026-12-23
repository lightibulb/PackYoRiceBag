"""reconciliation snapshot/settlement integrity guards (P3.5-V4)

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-23

Adds database-level consistency guards beyond application checks:
- reconciliation target supplier/branch/currency/contract matches P3.1 target;
- calculation/line/receipt/adjustment/discrepancy snapshots agree with their
  parent calculation, branch, currency, supplier, scope, and source receipt;
- line unit snapshots match the mass unit catalogue;
- settlement preparation agrees with the approved reconciliation/calculation;
- discrepancy values carry a typed kind and canonical numeric format.

Existing rows created by P3.5 satisfy these invariants; no data rewrite occurs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VALUE_KIND_COLUMN = """
ALTER TABLE procurement.reconciliation_discrepancy
    ADD COLUMN value_kind VARCHAR(16) NOT NULL DEFAULT 'text'
"""

_VALUE_KIND_CONSTRAINTS = """
ALTER TABLE procurement.reconciliation_discrepancy
    ADD CONSTRAINT ck_reconciliation_discrepancy_value_kind_allowed
    CHECK (value_kind IN ('numeric','text'));

ALTER TABLE procurement.reconciliation_discrepancy
    ADD CONSTRAINT ck_reconciliation_discrepancy_numeric_format
    CHECK (value_kind <> 'numeric' OR
           (value_unit IS NOT NULL AND
            (expected_value IS NULL OR
             expected_value ~ '^-?[0-9]+(\\.[0-9]+)?$') AND
            (actual_value IS NULL OR
             actual_value ~ '^-?[0-9]+(\\.[0-9]+)?$') AND
            (difference IS NULL OR
             difference ~ '^-?[0-9]+(\\.[0-9]+)?$')))
"""

_RECONCILIATION_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target_supplier UUID;
    target_branch UUID;
    target_currency VARCHAR(3);
    linked_contract UUID;
BEGIN
    IF NEW.purchase_order_id IS NOT NULL THEN
        SELECT po.supplier_party_id, po.branch_id, po.currency, po.contract_id
          INTO target_supplier, target_branch, target_currency, linked_contract
          FROM procurement.purchase_order po
         WHERE po.organization_id = NEW.organization_id
           AND po.id = NEW.purchase_order_id;
        IF NOT FOUND
           OR NEW.scope_type <> 'purchase_order'
           OR NEW.supplier_party_id IS DISTINCT FROM target_supplier
           OR NEW.branch_id IS DISTINCT FROM target_branch
           OR NEW.currency IS DISTINCT FROM target_currency
           OR NEW.contract_id IS DISTINCT FROM linked_contract THEN
            RAISE EXCEPTION 'procurement.reconciliation_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
    ELSE
        SELECT c.supplier_party_id, c.branch_id, c.currency
          INTO target_supplier, target_branch, target_currency
          FROM procurement.contract c
         WHERE c.organization_id = NEW.organization_id
           AND c.id = NEW.contract_id;
        IF NOT FOUND
           OR NEW.scope_type <> 'contract'
           OR NEW.supplier_party_id IS DISTINCT FROM target_supplier
           OR NEW.branch_id IS DISTINCT FROM target_branch
           OR NEW.currency IS DISTINCT FROM target_currency THEN
            RAISE EXCEPTION 'procurement.reconciliation_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

_CALCULATION_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_calculation_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target_branch UUID;
    target_supplier UUID;
    target_contract UUID;
    target_po UUID;
    target_currency VARCHAR(3);
BEGIN
    SELECT branch_id, supplier_party_id, contract_id, purchase_order_id, currency
      INTO target_branch, target_supplier, target_contract,
           target_po, target_currency
      FROM procurement.reconciliation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.reconciliation_id;
    IF NOT FOUND
       OR NEW.branch_id IS DISTINCT FROM target_branch
       OR NEW.supplier_party_id IS DISTINCT FROM target_supplier
       OR NEW.contract_id IS DISTINCT FROM target_contract
       OR NEW.purchase_order_id IS DISTINCT FROM target_po
       OR NEW.currency IS DISTINCT FROM target_currency THEN
        RAISE EXCEPTION 'procurement.reconciliation_calculation_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_LINE_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_line_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target_branch UUID;
    target_currency VARCHAR(3);
    target_contract UUID;
    target_po UUID;
    unit_dim VARCHAR(20);
    unit_factor NUMERIC(24, 12);
    basis_dim VARCHAR(20);
    basis_factor NUMERIC(24, 12);
    line_product UUID;
    line_variant UUID;
    line_contract UUID;
BEGIN
    SELECT branch_id, currency, contract_id, purchase_order_id
      INTO target_branch, target_currency, target_contract, target_po
      FROM procurement.reconciliation_calculation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_id;
    IF NOT FOUND
       OR NEW.branch_id IS DISTINCT FROM target_branch
       OR NEW.currency IS DISTINCT FROM target_currency THEN
        RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT dimension_code, factor_to_canonical
      INTO unit_dim, unit_factor
      FROM mdm.unit_of_measure
     WHERE organization_id = NEW.organization_id AND id = NEW.unit_id;
    IF NOT FOUND OR unit_dim IS DISTINCT FROM 'mass'
       OR unit_factor IS DISTINCT FROM NEW.unit_factor_snapshot THEN
        RAISE EXCEPTION 'procurement.reconciliation_line_unit_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT dimension_code, factor_to_canonical
      INTO basis_dim, basis_factor
      FROM mdm.unit_of_measure
     WHERE organization_id = NEW.organization_id
       AND id = NEW.price_basis_unit_id;
    IF NOT FOUND OR basis_dim IS DISTINCT FROM 'mass'
       OR basis_factor IS DISTINCT FROM NEW.price_basis_unit_factor_snapshot THEN
        RAISE EXCEPTION 'procurement.reconciliation_line_unit_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF target_po IS NOT NULL THEN
        IF NEW.line_type <> 'purchase_order_line'
           OR NEW.purchase_order_line_id IS NULL THEN
            RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
        SELECT product_id, product_variant_id, contract_line_id
          INTO line_product, line_variant, line_contract
          FROM procurement.purchase_order_line
         WHERE organization_id = NEW.organization_id
           AND id = NEW.purchase_order_line_id
           AND purchase_order_id = target_po;
        IF NOT FOUND OR line_product IS DISTINCT FROM NEW.product_id
           OR line_variant IS DISTINCT FROM NEW.product_variant_id
           OR line_contract IS DISTINCT FROM NEW.contract_line_id THEN
            RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.contract_line_id IS NOT NULL THEN
            SELECT contract_id, product_id, product_variant_id
              INTO line_contract, line_product, line_variant
              FROM procurement.contract_line
             WHERE organization_id = NEW.organization_id
               AND id = NEW.contract_line_id;
            IF NOT FOUND
               OR (target_contract IS NOT NULL
                   AND line_contract IS DISTINCT FROM target_contract)
               OR line_product IS DISTINCT FROM NEW.product_id
               OR line_variant IS DISTINCT FROM NEW.product_variant_id THEN
                RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
                    USING ERRCODE = '23514';
            END IF;
        END IF;
    ELSE
        IF NEW.line_type <> 'contract_line'
           OR NEW.purchase_order_line_id IS NOT NULL
           OR NEW.contract_line_id IS NULL THEN
            RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
        SELECT contract_id, product_id, product_variant_id
          INTO line_contract, line_product, line_variant
          FROM procurement.contract_line
         WHERE organization_id = NEW.organization_id
           AND id = NEW.contract_line_id;
        IF NOT FOUND OR line_contract IS DISTINCT FROM target_contract
           OR line_product IS DISTINCT FROM NEW.product_id
           OR line_variant IS DISTINCT FROM NEW.product_variant_id THEN
            RAISE EXCEPTION 'procurement.reconciliation_line_scope_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

_RECEIPT_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_receipt_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    calc_row procurement.reconciliation_calculation%ROWTYPE;
    pr_row procurement.purchase_receipt%ROWTYPE;
BEGIN
    SELECT * INTO calc_row
      FROM procurement.reconciliation_calculation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'procurement.reconciliation_receipt_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT * INTO pr_row
      FROM procurement.purchase_receipt
     WHERE organization_id = NEW.organization_id
       AND id = NEW.receipt_id;
    IF NOT FOUND OR pr_row.status <> 'posted'
       OR NEW.branch_id IS DISTINCT FROM calc_row.branch_id
       OR NEW.supplier_party_id IS DISTINCT FROM calc_row.supplier_party_id
       OR NEW.contract_id IS DISTINCT FROM calc_row.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM calc_row.purchase_order_id
       OR NEW.branch_id IS DISTINCT FROM pr_row.branch_id
       OR NEW.supplier_party_id IS DISTINCT FROM pr_row.supplier_party_id
       OR NEW.product_id IS DISTINCT FROM pr_row.product_id
       OR NEW.product_variant_id IS DISTINCT FROM pr_row.product_variant_id
       OR NEW.contract_id IS DISTINCT FROM pr_row.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM pr_row.purchase_order_id
       OR NEW.purchase_order_line_id
          IS DISTINCT FROM pr_row.purchase_order_line_id
       OR NEW.contract_line_id IS DISTINCT FROM pr_row.contract_line_id
       OR NEW.gate_entry_id IS DISTINCT FROM pr_row.gate_entry_id
       OR NEW.weighbridge_ticket_id
          IS DISTINCT FROM pr_row.weighbridge_ticket_id
       OR NEW.quality_inspection_id
          IS DISTINCT FROM pr_row.quality_inspection_id
       OR NEW.quality_decision_id IS DISTINCT FROM pr_row.quality_decision_id
       OR NEW.quality_evaluation_id
          IS DISTINCT FROM pr_row.quality_evaluation_id
       OR NEW.specification_id IS DISTINCT FROM pr_row.specification_id
       OR NEW.receipt_number IS DISTINCT FROM pr_row.receipt_number
       OR NEW.receipt_date IS DISTINCT FROM pr_row.receipt_date THEN
        RAISE EXCEPTION 'procurement.reconciliation_receipt_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_ADJUSTMENT_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_adjustment_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    calc_row procurement.reconciliation_calculation%ROWTYPE;
    line_row procurement.reconciliation_line%ROWTYPE;
    receipt_row procurement.reconciliation_receipt%ROWTYPE;
BEGIN
    SELECT * INTO calc_row
      FROM procurement.reconciliation_calculation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_id;
    IF NOT FOUND OR NEW.branch_id IS DISTINCT FROM calc_row.branch_id THEN
        RAISE EXCEPTION 'procurement.reconciliation_adjustment_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT * INTO line_row
      FROM procurement.reconciliation_line
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_line_id;
    IF NOT FOUND
       OR line_row.calculation_id IS DISTINCT FROM NEW.calculation_id
       OR line_row.branch_id IS DISTINCT FROM NEW.branch_id THEN
        RAISE EXCEPTION 'procurement.reconciliation_adjustment_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT * INTO receipt_row
      FROM procurement.reconciliation_receipt
     WHERE organization_id = NEW.organization_id
       AND calculation_id = NEW.calculation_id
       AND receipt_id = NEW.receipt_id;
    IF NOT FOUND
       OR receipt_row.branch_id IS DISTINCT FROM NEW.branch_id
       OR receipt_row.quality_evaluation_id
          IS DISTINCT FROM NEW.evaluation_id THEN
        RAISE EXCEPTION 'procurement.reconciliation_adjustment_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM procurement.deduction_policy
         WHERE organization_id = NEW.organization_id
           AND id = NEW.policy_id
    ) THEN
        RAISE EXCEPTION 'procurement.reconciliation_adjustment_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.parameter_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM procurement.quality_parameter
         WHERE organization_id = NEW.organization_id
           AND id = NEW.parameter_id
    ) THEN
        RAISE EXCEPTION 'procurement.reconciliation_adjustment_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_DISCREPANCY_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_discrepancy_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    calc_row procurement.reconciliation_calculation%ROWTYPE;
BEGIN
    SELECT * INTO calc_row
      FROM procurement.reconciliation_calculation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_id;
    IF NOT FOUND
       OR NEW.branch_id IS DISTINCT FROM calc_row.branch_id
       OR NEW.reconciliation_id IS DISTINCT FROM calc_row.reconciliation_id THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.calculation_line_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM procurement.reconciliation_line
         WHERE organization_id = NEW.organization_id
           AND id = NEW.calculation_line_id
           AND calculation_id = NEW.calculation_id
           AND branch_id = NEW.branch_id
    ) THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.source_receipt_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM procurement.reconciliation_receipt
         WHERE organization_id = NEW.organization_id
           AND receipt_id = NEW.source_receipt_id
           AND calculation_id = NEW.calculation_id
           AND branch_id = NEW.branch_id
    ) THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_SETTLEMENT_SCOPE_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.settlement_preparation_scope_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    rec_row procurement.reconciliation%ROWTYPE;
    calc_row procurement.reconciliation_calculation%ROWTYPE;
BEGIN
    SELECT * INTO rec_row
      FROM procurement.reconciliation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.reconciliation_id;
    IF NOT FOUND OR rec_row.status <> 'approved'
       OR rec_row.approved_calculation_id
          IS DISTINCT FROM NEW.calculation_id
       OR NEW.branch_id IS DISTINCT FROM rec_row.branch_id
       OR NEW.supplier_party_id IS DISTINCT FROM rec_row.supplier_party_id
       OR NEW.contract_id IS DISTINCT FROM rec_row.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM rec_row.purchase_order_id
       OR NEW.currency IS DISTINCT FROM rec_row.currency
       OR NEW.approved_at IS DISTINCT FROM rec_row.approved_at
       OR NEW.approved_by_id IS DISTINCT FROM rec_row.approved_by_id THEN
        RAISE EXCEPTION 'procurement.settlement_preparation_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    SELECT * INTO calc_row
      FROM procurement.reconciliation_calculation
     WHERE organization_id = NEW.organization_id
       AND id = NEW.calculation_id;
    IF NOT FOUND
       OR calc_row.reconciliation_id IS DISTINCT FROM NEW.reconciliation_id
       OR calc_row.branch_id IS DISTINCT FROM NEW.branch_id
       OR calc_row.supplier_party_id IS DISTINCT FROM NEW.supplier_party_id
       OR calc_row.contract_id IS DISTINCT FROM NEW.contract_id
       OR calc_row.purchase_order_id IS DISTINCT FROM NEW.purchase_order_id
       OR calc_row.currency IS DISTINCT FROM NEW.currency
       OR NEW.gross_commercial_amount
          IS DISTINCT FROM calc_row.gross_commercial_amount
       OR NEW.approved_adjustment_amount
          IS DISTINCT FROM calc_row.approved_adjustment_amount
       OR NEW.proposed_payable_amount
          IS DISTINCT FROM calc_row.proposed_payable_amount THEN
        RAISE EXCEPTION 'procurement.settlement_preparation_scope_invalid'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_TRIGGERS = """
CREATE TRIGGER trg_reconciliation_scope_guard
BEFORE INSERT OR UPDATE OF organization_id, branch_id, scope_type,
    supplier_party_id, contract_id, purchase_order_id, currency
ON procurement.reconciliation
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_scope_guard();

CREATE TRIGGER trg_reconciliation_calculation_scope_guard
BEFORE INSERT ON procurement.reconciliation_calculation
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_calculation_scope_guard();

CREATE TRIGGER trg_reconciliation_line_scope_guard
BEFORE INSERT ON procurement.reconciliation_line
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_line_scope_guard();

CREATE TRIGGER trg_reconciliation_receipt_scope_guard
BEFORE INSERT ON procurement.reconciliation_receipt
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_receipt_scope_guard();

CREATE TRIGGER trg_reconciliation_adjustment_scope_guard
BEFORE INSERT ON procurement.reconciliation_adjustment
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_adjustment_scope_guard();

CREATE TRIGGER trg_reconciliation_discrepancy_scope_guard
BEFORE INSERT ON procurement.reconciliation_discrepancy
FOR EACH ROW EXECUTE FUNCTION
    procurement.reconciliation_discrepancy_scope_guard();

CREATE TRIGGER trg_settlement_preparation_scope_guard
BEFORE INSERT ON procurement.settlement_preparation
FOR EACH ROW EXECUTE FUNCTION
    procurement.settlement_preparation_scope_guard();
"""

_DROP_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_settlement_preparation_scope_guard
    ON procurement.settlement_preparation;
DROP TRIGGER IF EXISTS trg_reconciliation_discrepancy_scope_guard
    ON procurement.reconciliation_discrepancy;
DROP TRIGGER IF EXISTS trg_reconciliation_adjustment_scope_guard
    ON procurement.reconciliation_adjustment;
DROP TRIGGER IF EXISTS trg_reconciliation_receipt_scope_guard
    ON procurement.reconciliation_receipt;
DROP TRIGGER IF EXISTS trg_reconciliation_line_scope_guard
    ON procurement.reconciliation_line;
DROP TRIGGER IF EXISTS trg_reconciliation_calculation_scope_guard
    ON procurement.reconciliation_calculation;
DROP TRIGGER IF EXISTS trg_reconciliation_scope_guard
    ON procurement.reconciliation;
"""

_DROP_FUNCTIONS = """
DROP FUNCTION IF EXISTS procurement.settlement_preparation_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_discrepancy_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_adjustment_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_receipt_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_line_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_calculation_scope_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_scope_guard();
"""

_DROP_VALUE_KIND = """
ALTER TABLE procurement.reconciliation_discrepancy
    DROP CONSTRAINT IF EXISTS ck_reconciliation_discrepancy_numeric_format;
ALTER TABLE procurement.reconciliation_discrepancy
    DROP CONSTRAINT IF EXISTS ck_reconciliation_discrepancy_value_kind_allowed;
ALTER TABLE procurement.reconciliation_discrepancy
    DROP COLUMN IF EXISTS value_kind;
"""


def upgrade() -> None:
    op.execute(sa.text(_VALUE_KIND_COLUMN))
    op.execute(sa.text(_VALUE_KIND_CONSTRAINTS))
    op.execute(sa.text(_RECONCILIATION_SCOPE_FUNCTION))
    op.execute(sa.text(_CALCULATION_SCOPE_FUNCTION))
    op.execute(sa.text(_LINE_SCOPE_FUNCTION))
    op.execute(sa.text(_RECEIPT_SCOPE_FUNCTION))
    op.execute(sa.text(_ADJUSTMENT_SCOPE_FUNCTION))
    op.execute(sa.text(_DISCREPANCY_SCOPE_FUNCTION))
    op.execute(sa.text(_SETTLEMENT_SCOPE_FUNCTION))
    op.execute(sa.text(_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP_TRIGGERS))
    op.execute(sa.text(_DROP_FUNCTIONS))
    op.execute(sa.text(_DROP_VALUE_KIND))
