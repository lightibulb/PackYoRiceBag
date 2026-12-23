"""inventory receiving subset and purchase receipts (P3.4)

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-23

Creates the minimal approved inventory architecture (ADR-007 / P0.3 D6) for
receiving: inventory.lot, inventory.stock_transaction, inventory.stock_movement,
inventory.stock_balance. Creates procurement.purchase_receipt linking finalized
weighbridge and authoritative quality evidence to posted physical inventory
movements. Extends procurement.document_sequence with purchase_receipt and seeds
6 frozen procurement capabilities. Adds immutability/append-only triggers.

No supplier payment, AP/GL, tax, settlement, production, sales, or P3.5 logic is
created here. All SQL is assigned literals with lines <= 100 chars.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_SEQUENCE_DROP = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

_DOCUMENT_SEQUENCE_ADD = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN
           ('contract','purchase_order','gate_entry','weighbridge_ticket',
            'quality_inspection','purchase_receipt'))
"""

_LOT = """
CREATE TABLE inventory.lot (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    lot_code VARCHAR(64) NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    supplier_party_id UUID,
    owner_party_id UUID,
    custody_class VARCHAR(20) NOT NULL DEFAULT 'owned',
    stage_code VARCHAR(32) NOT NULL DEFAULT 'paddy',
    condition_code VARCHAR(24) NOT NULL DEFAULT 'unrestricted',
    origin_module VARCHAR(32) NOT NULL,
    origin_document_id UUID NOT NULL,
    origin_document_number VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    CONSTRAINT pk_lot PRIMARY KEY (id),
    CONSTRAINT uq_lot_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_lot_org_code UNIQUE (organization_id, lot_code),
    CONSTRAINT uq_lot_origin
        UNIQUE (organization_id, origin_module, origin_document_id),
    CONSTRAINT ck_lot_code_not_empty CHECK (length(lot_code) > 0),
    CONSTRAINT ck_lot_stage_not_empty CHECK (length(stage_code) > 0),
    CONSTRAINT ck_lot_custody_allowed
        CHECK (custody_class IN
               ('owned','toll_in','amanat_in','consignment_in','customer_owned')),
    CONSTRAINT ck_lot_condition_allowed
        CHECK (condition_code IN ('unrestricted','quarantine','damaged','blocked')),
    CONSTRAINT ck_lot_owner_consistency
        CHECK ((custody_class = 'owned' AND owner_party_id IS NULL) OR
               (custody_class <> 'owned' AND owner_party_id IS NOT NULL)),
    CONSTRAINT fk_lot_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_branch_org FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_product_org FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_supplier_org
        FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_owner_org
        FOREIGN KEY (organization_id, owner_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_lot_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_STOCK_TRANSACTION = """
CREATE TABLE inventory.stock_transaction (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    transaction_type VARCHAR(40) NOT NULL,
    source_module VARCHAR(32) NOT NULL,
    source_document_id UUID NOT NULL,
    source_document_number VARCHAR(64) NOT NULL,
    reversal_of_transaction_id UUID,
    posted_at TIMESTAMPTZ NOT NULL,
    posted_by_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_stock_transaction PRIMARY KEY (id),
    CONSTRAINT uq_stock_transaction_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_stock_transaction_source
        UNIQUE (organization_id, source_module, source_document_id,
                transaction_type),
    CONSTRAINT ck_stock_transaction_type_allowed
        CHECK (transaction_type IN
               ('purchase_receipt','purchase_receipt_reversal')),
    CONSTRAINT ck_stock_transaction_source_not_empty
        CHECK (length(source_module) > 0),
    CONSTRAINT fk_stock_transaction_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_transaction_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_transaction_reversal_org
        FOREIGN KEY (organization_id, reversal_of_transaction_id)
        REFERENCES inventory.stock_transaction (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_stock_transaction_posted_by FOREIGN KEY (posted_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_STOCK_MOVEMENT = """
CREATE TABLE inventory.stock_movement (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    transaction_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    movement_kind VARCHAR(16) NOT NULL,
    location_id UUID NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    lot_id UUID NOT NULL,
    owner_party_id UUID,
    custody_class VARCHAR(20) NOT NULL,
    stage_code VARCHAR(32) NOT NULL,
    condition_code VARCHAR(24) NOT NULL,
    quantity_delta NUMERIC(18,12) NOT NULL,
    unit_code VARCHAR(20) NOT NULL DEFAULT 'KG',
    source_module VARCHAR(32) NOT NULL,
    source_document_id UUID NOT NULL,
    source_line_no INTEGER NOT NULL DEFAULT 1,
    source_document_number VARCHAR(64) NOT NULL,
    posted_at TIMESTAMPTZ NOT NULL,
    posted_by_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_stock_movement PRIMARY KEY (id),
    CONSTRAINT uq_stock_movement_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_stock_movement_transaction_sequence
        UNIQUE (transaction_id, sequence_no),
    CONSTRAINT uq_stock_movement_source_kind
        UNIQUE (organization_id, source_module, source_document_id,
                source_line_no, movement_kind),
    CONSTRAINT ck_stock_movement_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT ck_stock_movement_source_line_positive CHECK (source_line_no >= 1),
    CONSTRAINT ck_stock_movement_kind_allowed
        CHECK (movement_kind IN ('receipt','reversal')),
    CONSTRAINT ck_stock_movement_quantity_sign
        CHECK ((movement_kind = 'receipt' AND quantity_delta > 0) OR
               (movement_kind = 'reversal' AND quantity_delta < 0)),
    CONSTRAINT ck_stock_movement_unit_allowed CHECK (unit_code = 'KG'),
    CONSTRAINT ck_stock_movement_stage_not_empty CHECK (length(stage_code) > 0),
    CONSTRAINT ck_stock_movement_custody_allowed
        CHECK (custody_class IN
               ('owned','toll_in','amanat_in','consignment_in','customer_owned')),
    CONSTRAINT ck_stock_movement_condition_allowed
        CHECK (condition_code IN ('unrestricted','quarantine','damaged','blocked')),
    CONSTRAINT fk_stock_movement_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_transaction_org
        FOREIGN KEY (organization_id, transaction_id)
        REFERENCES inventory.stock_transaction (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_location_org
        FOREIGN KEY (organization_id, location_id)
        REFERENCES org.storage_location (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_lot_org
        FOREIGN KEY (organization_id, lot_id)
        REFERENCES inventory.lot (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_owner_org
        FOREIGN KEY (organization_id, owner_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_posted_by FOREIGN KEY (posted_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_STOCK_BALANCE = """
CREATE TABLE inventory.stock_balance (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    location_id UUID NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    lot_id UUID NOT NULL,
    owner_party_id UUID,
    custody_class VARCHAR(20) NOT NULL,
    stage_code VARCHAR(32) NOT NULL,
    condition_code VARCHAR(24) NOT NULL,
    on_hand_qty NUMERIC(18,12) NOT NULL DEFAULT 0,
    reserved_qty NUMERIC(18,12) NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_stock_balance PRIMARY KEY (id),
    CONSTRAINT uq_stock_balance_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_stock_balance_on_hand_non_negative CHECK (on_hand_qty >= 0),
    CONSTRAINT ck_stock_balance_reserved_non_negative CHECK (reserved_qty >= 0),
    CONSTRAINT ck_stock_balance_reserved_within_on_hand
        CHECK (reserved_qty <= on_hand_qty),
    CONSTRAINT ck_stock_balance_stage_not_empty CHECK (length(stage_code) > 0),
    CONSTRAINT ck_stock_balance_custody_allowed
        CHECK (custody_class IN
               ('owned','toll_in','amanat_in','consignment_in','customer_owned')),
    CONSTRAINT ck_stock_balance_condition_allowed
        CHECK (condition_code IN ('unrestricted','quarantine','damaged','blocked')),
    CONSTRAINT fk_stock_balance_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_location_org
        FOREIGN KEY (organization_id, location_id)
        REFERENCES org.storage_location (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_lot_org
        FOREIGN KEY (organization_id, lot_id)
        REFERENCES inventory.lot (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_balance_owner_org
        FOREIGN KEY (organization_id, owner_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT
)
"""

_PURCHASE_RECEIPT = """
CREATE TABLE procurement.purchase_receipt (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    receipt_number VARCHAR(64) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'draft',
    receipt_date DATE NOT NULL,
    supplier_party_id UUID NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    contract_id UUID,
    purchase_order_id UUID,
    purchase_order_line_id UUID,
    contract_line_id UUID,
    gate_entry_id UUID NOT NULL,
    weighbridge_ticket_id UUID NOT NULL,
    quality_inspection_id UUID NOT NULL,
    quality_decision_id UUID NOT NULL,
    quality_evaluation_id UUID NOT NULL,
    specification_id UUID NOT NULL,
    warehouse_id UUID NOT NULL,
    location_id UUID NOT NULL,
    lot_id UUID,
    inventory_transaction_id UUID,
    inventory_movement_id UUID,
    physical_quantity NUMERIC(18,12) NOT NULL,
    inventory_quantity NUMERIC(18,12) NOT NULL,
    quality_adjusted_quantity NUMERIC(18,12) NOT NULL,
    unit_code VARCHAR(20) NOT NULL DEFAULT 'KG',
    quality_snapshot JSONB NOT NULL,
    notes TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    posted_at TIMESTAMPTZ,
    posted_by_id UUID,
    cancelled_at TIMESTAMPTZ,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    reversed_at TIMESTAMPTZ,
    reversed_by_id UUID,
    reverse_reason TEXT,
    reversal_transaction_id UUID,
    reversal_movement_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_purchase_receipt PRIMARY KEY (id),
    CONSTRAINT uq_purchase_receipt_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_purchase_receipt_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_purchase_receipt_org_number
        UNIQUE (organization_id, receipt_number),
    CONSTRAINT ck_purchase_receipt_status_allowed
        CHECK (status IN ('draft','posted','cancelled','reversed')),
    CONSTRAINT ck_purchase_receipt_physical_positive CHECK (physical_quantity > 0),
    CONSTRAINT ck_purchase_receipt_inventory_positive CHECK (inventory_quantity > 0),
    CONSTRAINT ck_purchase_receipt_inventory_equals_physical
        CHECK (inventory_quantity = physical_quantity),
    CONSTRAINT ck_purchase_receipt_adjusted_non_negative
        CHECK (quality_adjusted_quantity >= 0),
    CONSTRAINT ck_purchase_receipt_adjusted_within_physical
        CHECK (quality_adjusted_quantity <= physical_quantity),
    CONSTRAINT ck_purchase_receipt_unit_allowed CHECK (unit_code = 'KG'),
    CONSTRAINT ck_purchase_receipt_snapshot_object
        CHECK (jsonb_typeof(quality_snapshot) = 'object'),
    CONSTRAINT ck_purchase_receipt_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_purchase_receipt_commitment_present
        CHECK (contract_id IS NOT NULL OR purchase_order_id IS NOT NULL),
    CONSTRAINT ck_purchase_receipt_po_line_requires_po
        CHECK (purchase_order_line_id IS NULL OR purchase_order_id IS NOT NULL),
    CONSTRAINT ck_purchase_receipt_contract_line_requires_contract
        CHECK (contract_line_id IS NULL OR contract_id IS NOT NULL),
    CONSTRAINT ck_purchase_receipt_posted_fields
        CHECK (status <> 'posted' OR
               (posted_at IS NOT NULL AND posted_by_id IS NOT NULL
                AND lot_id IS NOT NULL AND inventory_transaction_id IS NOT NULL
                AND inventory_movement_id IS NOT NULL)),
    CONSTRAINT ck_purchase_receipt_cancelled_fields
        CHECK (status <> 'cancelled' OR
               (cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL
                AND cancel_reason IS NOT NULL)),
    CONSTRAINT ck_purchase_receipt_reversed_fields
        CHECK (status <> 'reversed' OR
               (reversed_at IS NOT NULL AND reversed_by_id IS NOT NULL
                AND reverse_reason IS NOT NULL AND lot_id IS NOT NULL
                AND inventory_transaction_id IS NOT NULL
                AND inventory_movement_id IS NOT NULL
                AND reversal_transaction_id IS NOT NULL
                AND reversal_movement_id IS NOT NULL)),
    CONSTRAINT ck_purchase_receipt_draft_fields
        CHECK (status <> 'draft' OR
               (posted_at IS NULL AND posted_by_id IS NULL
                AND cancelled_at IS NULL AND cancelled_by_id IS NULL
                AND cancel_reason IS NULL AND reversed_at IS NULL
                AND reversed_by_id IS NULL AND reverse_reason IS NULL
                AND lot_id IS NULL AND inventory_transaction_id IS NULL
                AND inventory_movement_id IS NULL
                AND reversal_transaction_id IS NULL
                AND reversal_movement_id IS NULL)),
    CONSTRAINT ck_purchase_receipt_cancel_only_cancelled
        CHECK (status = 'cancelled' OR
               (cancelled_at IS NULL AND cancelled_by_id IS NULL
                AND cancel_reason IS NULL)),
    CONSTRAINT ck_purchase_receipt_reverse_only_reversed
        CHECK (status = 'reversed' OR
               (reversed_at IS NULL AND reversed_by_id IS NULL
                AND reverse_reason IS NULL AND reversal_transaction_id IS NULL
                AND reversal_movement_id IS NULL)),
    CONSTRAINT ck_purchase_receipt_posted_only_posted_or_reversed
        CHECK (status IN ('posted','reversed') OR
               (posted_at IS NULL AND posted_by_id IS NULL AND lot_id IS NULL
                AND inventory_transaction_id IS NULL
                AND inventory_movement_id IS NULL)),
    CONSTRAINT fk_purchase_receipt_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_supplier_org
        FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_purchase_order_org
        FOREIGN KEY (organization_id, purchase_order_id)
        REFERENCES procurement.purchase_order (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_po_line_org
        FOREIGN KEY (organization_id, purchase_order_line_id)
        REFERENCES procurement.purchase_order_line (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_contract_line_org
        FOREIGN KEY (organization_id, contract_line_id)
        REFERENCES procurement.contract_line (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_gate_entry_branch
        FOREIGN KEY (organization_id, branch_id, gate_entry_id)
        REFERENCES procurement.gate_entry (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_ticket_branch
        FOREIGN KEY (organization_id, branch_id, weighbridge_ticket_id)
        REFERENCES procurement.weighbridge_ticket (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_inspection_branch
        FOREIGN KEY (organization_id, branch_id, quality_inspection_id)
        REFERENCES procurement.quality_inspection
            (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_decision_branch
        FOREIGN KEY (organization_id, branch_id, quality_decision_id)
        REFERENCES procurement.quality_decision (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_evaluation_org
        FOREIGN KEY (organization_id, quality_evaluation_id)
        REFERENCES procurement.quality_evaluation (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_specification_org
        FOREIGN KEY (organization_id, specification_id)
        REFERENCES procurement.quality_specification (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_warehouse_org
        FOREIGN KEY (organization_id, warehouse_id)
        REFERENCES org.warehouse (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_location_org
        FOREIGN KEY (organization_id, location_id)
        REFERENCES org.storage_location (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_lot_org
        FOREIGN KEY (organization_id, lot_id)
        REFERENCES inventory.lot (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_inventory_transaction_org
        FOREIGN KEY (organization_id, inventory_transaction_id)
        REFERENCES inventory.stock_transaction (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_inventory_movement_org
        FOREIGN KEY (organization_id, inventory_movement_id)
        REFERENCES inventory.stock_movement (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_reversal_transaction_org
        FOREIGN KEY (organization_id, reversal_transaction_id)
        REFERENCES inventory.stock_transaction (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_reversal_movement_org
        FOREIGN KEY (organization_id, reversal_movement_id)
        REFERENCES inventory.stock_movement (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_posted_by FOREIGN KEY (posted_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_cancelled_by FOREIGN KEY (cancelled_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_receipt_reversed_by FOREIGN KEY (reversed_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """CREATE INDEX ix_lot_org_product
       ON inventory.lot (organization_id, product_id)""",
    """CREATE INDEX ix_lot_org_branch
       ON inventory.lot (organization_id, branch_id)""",
    """CREATE INDEX ix_lot_org_supplier
       ON inventory.lot (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_stock_transaction_source
       ON inventory.stock_transaction
       (organization_id, source_module, source_document_id)""",
    """CREATE INDEX ix_stock_transaction_org_posted
       ON inventory.stock_transaction (organization_id, posted_at)""",
    """CREATE INDEX ix_stock_movement_org_lot
       ON inventory.stock_movement (organization_id, lot_id)""",
    """CREATE INDEX ix_stock_movement_org_location
       ON inventory.stock_movement (organization_id, location_id)""",
    """CREATE INDEX ix_stock_movement_org_source
       ON inventory.stock_movement
       (organization_id, source_module, source_document_id)""",
    """CREATE INDEX ix_stock_movement_transaction
       ON inventory.stock_movement (organization_id, transaction_id)""",
    """CREATE INDEX ix_stock_movement_product
       ON inventory.stock_movement (organization_id, product_id)""",
    """CREATE INDEX ix_stock_balance_org_lot
       ON inventory.stock_balance (organization_id, lot_id)""",
    """CREATE INDEX ix_stock_balance_org_location
       ON inventory.stock_balance (organization_id, location_id)""",
    """CREATE INDEX ix_stock_balance_org_product
       ON inventory.stock_balance (organization_id, product_id)""",
    """CREATE UNIQUE INDEX uq_stock_balance_key
       ON inventory.stock_balance
       (organization_id, branch_id, location_id, product_id,
        product_variant_id, lot_id, owner_party_id, custody_class,
        stage_code, condition_code)
       NULLS NOT DISTINCT""",
    """CREATE INDEX ix_purchase_receipt_org_status
       ON procurement.purchase_receipt (organization_id, status)""",
    """CREATE INDEX ix_purchase_receipt_org_branch_status
       ON procurement.purchase_receipt (organization_id, branch_id, status)""",
    """CREATE INDEX ix_purchase_receipt_org_supplier
       ON procurement.purchase_receipt (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_purchase_receipt_org_product
       ON procurement.purchase_receipt (organization_id, product_id)""",
    """CREATE INDEX ix_purchase_receipt_org_contract
       ON procurement.purchase_receipt (organization_id, contract_id)""",
    """CREATE INDEX ix_purchase_receipt_org_purchase_order
       ON procurement.purchase_receipt (organization_id, purchase_order_id)""",
    """CREATE INDEX ix_purchase_receipt_po_line
       ON procurement.purchase_receipt
       (organization_id, purchase_order_line_id)""",
    """CREATE INDEX ix_purchase_receipt_contract_line
       ON procurement.purchase_receipt (organization_id, contract_line_id)""",
    """CREATE INDEX ix_purchase_receipt_gate_entry
       ON procurement.purchase_receipt (organization_id, gate_entry_id)""",
    """CREATE INDEX ix_purchase_receipt_ticket
       ON procurement.purchase_receipt (organization_id, weighbridge_ticket_id)""",
    """CREATE INDEX ix_purchase_receipt_inspection
       ON procurement.purchase_receipt (organization_id, quality_inspection_id)""",
    """CREATE INDEX ix_purchase_receipt_decision
       ON procurement.purchase_receipt (organization_id, quality_decision_id)""",
    """CREATE INDEX ix_purchase_receipt_org_date
       ON procurement.purchase_receipt (organization_id, receipt_date)""",
    """CREATE INDEX ix_purchase_receipt_org_warehouse
       ON procurement.purchase_receipt (organization_id, warehouse_id)""",
    """CREATE INDEX ix_purchase_receipt_org_location
       ON procurement.purchase_receipt (organization_id, location_id)""",
    """CREATE UNIQUE INDEX uq_purchase_receipt_active_ticket
       ON procurement.purchase_receipt (organization_id, weighbridge_ticket_id)
       WHERE status IN ('draft','posted')""",
    """CREATE UNIQUE INDEX uq_purchase_receipt_active_decision
       ON procurement.purchase_receipt (organization_id, quality_decision_id)
       WHERE status IN ('draft','posted')""",
)

_GUARD_FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION inventory.lot_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'inventory.lot_immutable' USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION inventory.stock_transaction_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'inventory.stock_transaction_immutable' USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION inventory.stock_movement_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'inventory.stock_movement_immutable' USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION inventory.stock_balance_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'inventory.stock_balance_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.location_id IS DISTINCT FROM OLD.location_id
       OR NEW.product_id IS DISTINCT FROM OLD.product_id
       OR NEW.product_variant_id IS DISTINCT FROM OLD.product_variant_id
       OR NEW.lot_id IS DISTINCT FROM OLD.lot_id
       OR NEW.owner_party_id IS DISTINCT FROM OLD.owner_party_id
       OR NEW.custody_class IS DISTINCT FROM OLD.custody_class
       OR NEW.stage_code IS DISTINCT FROM OLD.stage_code
       OR NEW.condition_code IS DISTINCT FROM OLD.condition_code
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'inventory.stock_balance_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION procurement.purchase_receipt_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.receipt_number IS DISTINCT FROM OLD.receipt_number
       OR NEW.supplier_party_id IS DISTINCT FROM OLD.supplier_party_id
       OR NEW.product_id IS DISTINCT FROM OLD.product_id
       OR NEW.product_variant_id IS DISTINCT FROM OLD.product_variant_id
       OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM OLD.purchase_order_id
       OR NEW.purchase_order_line_id IS DISTINCT FROM OLD.purchase_order_line_id
       OR NEW.contract_line_id IS DISTINCT FROM OLD.contract_line_id
       OR NEW.gate_entry_id IS DISTINCT FROM OLD.gate_entry_id
       OR NEW.weighbridge_ticket_id IS DISTINCT FROM OLD.weighbridge_ticket_id
       OR NEW.quality_inspection_id IS DISTINCT FROM OLD.quality_inspection_id
       OR NEW.quality_decision_id IS DISTINCT FROM OLD.quality_decision_id
       OR NEW.quality_evaluation_id IS DISTINCT FROM OLD.quality_evaluation_id
       OR NEW.specification_id IS DISTINCT FROM OLD.specification_id
       OR NEW.physical_quantity IS DISTINCT FROM OLD.physical_quantity
       OR NEW.inventory_quantity IS DISTINCT FROM OLD.inventory_quantity
       OR NEW.quality_adjusted_quantity
          IS DISTINCT FROM OLD.quality_adjusted_quantity
       OR NEW.unit_code IS DISTINCT FROM OLD.unit_code
       OR NEW.quality_snapshot IS DISTINCT FROM OLD.quality_snapshot
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id THEN
        RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status IN ('cancelled','reversed') THEN
        RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'draft' THEN
        IF NEW.status IS DISTINCT FROM OLD.status
           AND NEW.status NOT IN ('posted','cancelled') THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.status IS DISTINCT FROM OLD.status
           AND (NEW.warehouse_id IS DISTINCT FROM OLD.warehouse_id
                OR NEW.location_id IS DISTINCT FROM OLD.location_id
                OR NEW.receipt_date IS DISTINCT FROM OLD.receipt_date
                OR NEW.notes IS DISTINCT FROM OLD.notes) THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status = 'posted' THEN
        IF NEW.status IS DISTINCT FROM 'reversed' THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.warehouse_id IS DISTINCT FROM OLD.warehouse_id
           OR NEW.location_id IS DISTINCT FROM OLD.location_id
           OR NEW.receipt_date IS DISTINCT FROM OLD.receipt_date
           OR NEW.notes IS DISTINCT FROM OLD.notes
           OR NEW.posted_at IS DISTINCT FROM OLD.posted_at
           OR NEW.posted_by_id IS DISTINCT FROM OLD.posted_by_id
           OR NEW.lot_id IS DISTINCT FROM OLD.lot_id
           OR NEW.inventory_transaction_id
              IS DISTINCT FROM OLD.inventory_transaction_id
           OR NEW.inventory_movement_id IS DISTINCT FROM OLD.inventory_movement_id
           OR NEW.cancelled_at IS DISTINCT FROM OLD.cancelled_at
           OR NEW.cancelled_by_id IS DISTINCT FROM OLD.cancelled_by_id
           OR NEW.cancel_reason IS DISTINCT FROM OLD.cancel_reason THEN
            RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'procurement.purchase_receipt_immutable'
        USING ERRCODE = '23514';
END;
$$;
"""

_GUARD_TRIGGERS = """
CREATE TRIGGER trg_lot_guard
BEFORE UPDATE OR DELETE ON inventory.lot
FOR EACH ROW EXECUTE FUNCTION inventory.lot_guard();

CREATE TRIGGER trg_stock_transaction_guard
BEFORE UPDATE OR DELETE ON inventory.stock_transaction
FOR EACH ROW EXECUTE FUNCTION inventory.stock_transaction_guard();

CREATE TRIGGER trg_stock_movement_guard
BEFORE UPDATE OR DELETE ON inventory.stock_movement
FOR EACH ROW EXECUTE FUNCTION inventory.stock_movement_guard();

CREATE TRIGGER trg_stock_balance_guard
BEFORE UPDATE OR DELETE ON inventory.stock_balance
FOR EACH ROW EXECUTE FUNCTION inventory.stock_balance_guard();

CREATE TRIGGER trg_purchase_receipt_guard
BEFORE UPDATE OR DELETE ON procurement.purchase_receipt
FOR EACH ROW EXECUTE FUNCTION procurement.purchase_receipt_guard();
"""

_DROP_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_purchase_receipt_guard
    ON procurement.purchase_receipt;
DROP TRIGGER IF EXISTS trg_stock_balance_guard ON inventory.stock_balance;
DROP TRIGGER IF EXISTS trg_stock_movement_guard ON inventory.stock_movement;
DROP TRIGGER IF EXISTS trg_stock_transaction_guard ON inventory.stock_transaction;
DROP TRIGGER IF EXISTS trg_lot_guard ON inventory.lot;
"""

_DROP_FUNCTIONS = """
DROP FUNCTION IF EXISTS procurement.purchase_receipt_guard();
DROP FUNCTION IF EXISTS inventory.stock_balance_guard();
DROP FUNCTION IF EXISTS inventory.stock_movement_guard();
DROP FUNCTION IF EXISTS inventory.stock_transaction_guard();
DROP FUNCTION IF EXISTS inventory.lot_guard();
"""

PERMISSION_INSERT = """
INSERT INTO iam.permission (id, code, module, description)
VALUES (:id, :code, :module, :description)
ON CONFLICT (code) DO NOTHING
"""

# Frozen RFC 9562 v7-shaped constants. Descriptions MUST match
# procurement/application/permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000006e1",
        "procurement:purchase_receipts.read",
        "List and view purchase receipts and their receiving evidence.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006e2",
        "procurement:purchase_receipts.create",
        "Create draft purchase receipts from eligible quality decisions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006e3",
        "procurement:purchase_receipts.update",
        "Update permitted draft purchase receipt fields.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006e4",
        "procurement:purchase_receipts.post",
        "Post purchase receipts and create authoritative inventory movements.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006e5",
        "procurement:purchase_receipts.cancel",
        "Cancel draft purchase receipts with a reason.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006e6",
        "procurement:purchase_receipts.reverse",
        "Reverse posted purchase receipts with a compensating movement.",
    ),
)

_DOCUMENT_SEQUENCE_RESTORE = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

_DOCUMENT_SEQUENCE_RESTORE_ADD = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN
           ('contract','purchase_order','gate_entry','weighbridge_ticket',
            'quality_inspection'))
"""


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS inventory"))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_DROP))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_ADD))
    op.execute(sa.text(_LOT))
    op.execute(sa.text(_STOCK_TRANSACTION))
    op.execute(sa.text(_STOCK_MOVEMENT))
    op.execute(sa.text(_STOCK_BALANCE))
    op.execute(sa.text(_PURCHASE_RECEIPT))
    for statement in _INDEXES:
        op.execute(sa.text(statement))
    op.execute(sa.text(_GUARD_FUNCTIONS))
    op.execute(sa.text(_GUARD_TRIGGERS))
    bind = op.get_bind()
    stmt = sa.text(PERMISSION_INSERT)
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            stmt,
            {
                "id": identifier,
                "code": code,
                "module": "procurement",
                "description": description,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(sa.text(_DROP_TRIGGERS))
    op.execute(sa.text(_DROP_FUNCTIONS))
    op.execute(sa.text("DROP TABLE procurement.purchase_receipt"))
    op.execute(sa.text("DROP TABLE inventory.stock_balance"))
    op.execute(sa.text("DROP TABLE inventory.stock_movement"))
    op.execute(sa.text("DROP TABLE inventory.stock_transaction"))
    op.execute(sa.text("DROP TABLE inventory.lot"))
    op.execute(sa.text("DROP SCHEMA inventory"))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_RESTORE))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_RESTORE_ADD))
