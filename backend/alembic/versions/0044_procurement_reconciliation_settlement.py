"""procurement reconciliation and settlement preparation (P3.5)

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-23

Creates immutable reconciliation calculation snapshots, line/receipt/adjustment
evidence, discrepancy workflow, and proposed supplier settlement preparation
records. Extends document_sequence with reconciliation/settlement_preparation
and seeds 10 frozen organization-scoped capabilities.

No payment execution, supplier payable ledger, general ledger, tax execution,
or Phase 4 functionality is created. All SQL is assigned literals with lines
<= 100 chars.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RECONCILIATION = """
CREATE TABLE procurement.reconciliation (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    reconciliation_number VARCHAR(64) NOT NULL,
    scope_type VARCHAR(24) NOT NULL,
    supplier_party_id UUID NOT NULL,
    contract_id UUID,
    purchase_order_id UUID,
    currency VARCHAR(3) NOT NULL,
    status VARCHAR(20) DEFAULT 'draft' NOT NULL,
    reconciliation_date DATE NOT NULL,
    notes TEXT,
    version INTEGER DEFAULT '0' NOT NULL,
    approved_calculation_id UUID,
    approved_at TIMESTAMP WITH TIME ZONE,
    approved_by_id UUID,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    superseded_at TIMESTAMP WITH TIME ZONE,
    superseded_by_id UUID,
    supersede_reason TEXT,
    superseded_by_reconciliation_id UUID,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_reconciliation PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_branch_id UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_reconciliation_org_number UNIQUE (organization_id, reconciliation_number),
    CONSTRAINT ck_reconciliation_status_allowed CHECK (status IN
        ('draft','calculated','approved','cancelled','superseded')),
    CONSTRAINT ck_reconciliation_scope_allowed CHECK (scope_type IN
        ('purchase_order','contract')),
    CONSTRAINT ck_reconciliation_scope_target CHECK ((scope_type = 'purchase_order' AND
        purchase_order_id IS NOT NULL) OR (scope_type = 'contract' AND contract_id IS NOT NULL
        AND purchase_order_id IS NULL)),
    CONSTRAINT ck_reconciliation_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_reconciliation_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_reconciliation_approved_pair CHECK ((approved_at IS NULL) = (approved_by_id IS
        NULL)),
    CONSTRAINT ck_reconciliation_approved_fields CHECK (status NOT IN ('approved','superseded')
        OR (approved_at IS NOT NULL AND approved_by_id IS NOT NULL AND approved_calculation_id
        IS NOT NULL)),
    CONSTRAINT ck_reconciliation_approved_only_approved_states CHECK (status IN
        ('approved','superseded') OR (approved_at IS NULL AND approved_by_id IS NULL AND
        approved_calculation_id IS NULL)),
    CONSTRAINT ck_reconciliation_cancelled_pair CHECK ((cancelled_at IS NULL) = (cancelled_by_id
        IS NULL)),
    CONSTRAINT ck_reconciliation_cancelled_fields CHECK (status <> 'cancelled' OR (cancelled_at
        IS NOT NULL AND cancelled_by_id IS NOT NULL AND cancel_reason IS NOT NULL)),
    CONSTRAINT ck_reconciliation_cancel_only_cancelled CHECK (status = 'cancelled' OR
        (cancelled_at IS NULL AND cancelled_by_id IS NULL AND cancel_reason IS NULL)),
    CONSTRAINT ck_reconciliation_superseded_pair CHECK ((superseded_at IS NULL) =
        (superseded_by_id IS NULL)),
    CONSTRAINT ck_reconciliation_superseded_fields CHECK (status <> 'superseded' OR
        (superseded_at IS NOT NULL AND superseded_by_id IS NOT NULL AND supersede_reason IS NOT
        NULL AND superseded_by_reconciliation_id IS NOT NULL)),
    CONSTRAINT ck_reconciliation_supersede_only_superseded CHECK (status = 'superseded' OR
        (superseded_at IS NULL AND superseded_by_id IS NULL AND supersede_reason IS NULL AND
        superseded_by_reconciliation_id IS NULL)),
    CONSTRAINT fk_reconciliation_organization FOREIGN KEY(organization_id) REFERENCES
        org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_branch_org FOREIGN KEY(organization_id, branch_id) REFERENCES
        org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_supplier_org FOREIGN KEY(organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_contract_org FOREIGN KEY(organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_purchase_order_org FOREIGN KEY(organization_id,
        purchase_order_id) REFERENCES procurement.purchase_order (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_superseded_by_org FOREIGN KEY(organization_id,
        superseded_by_reconciliation_id) REFERENCES procurement.reconciliation (organization_id,
        id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_created_by FOREIGN KEY(created_by_id) REFERENCES iam."user"
        (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_updated_by FOREIGN KEY(updated_by_id) REFERENCES iam."user"
        (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_approved_by FOREIGN KEY(approved_by_id) REFERENCES iam."user"
        (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_cancelled_by FOREIGN KEY(cancelled_by_id) REFERENCES iam."user"
        (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_superseded_by FOREIGN KEY(superseded_by_id) REFERENCES
        iam."user" (id) ON DELETE RESTRICT
)
"""

_RECONCILIATION_CALCULATION = """
CREATE TABLE procurement.reconciliation_calculation (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    reconciliation_id UUID NOT NULL,
    version_no INTEGER NOT NULL,
    supplier_party_id UUID NOT NULL,
    contract_id UUID,
    purchase_order_id UUID,
    currency VARCHAR(3) NOT NULL,
    source_fingerprint VARCHAR(64) NOT NULL,
    gross_commercial_amount NUMERIC(18, 2) NOT NULL,
    approved_adjustment_amount NUMERIC(18, 2) NOT NULL,
    proposed_payable_amount NUMERIC(18, 2) NOT NULL,
    source_snapshot JSONB NOT NULL,
    calculated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    calculated_by_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reconciliation_calculation PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_calculation_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_calculation_branch_id UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_reconciliation_calculation_version UNIQUE (reconciliation_id, version_no),
    CONSTRAINT ck_reconciliation_calculation_version_positive CHECK (version_no >= 1),
    CONSTRAINT ck_reconciliation_calculation_fingerprint_length CHECK
        (length(source_fingerprint) = 64),
    CONSTRAINT ck_reconciliation_calculation_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_reconciliation_calculation_gross_non_negative CHECK (gross_commercial_amount
        >= 0),
    CONSTRAINT ck_reconciliation_calculation_adjustment_non_negative CHECK
        (approved_adjustment_amount >= 0),
    CONSTRAINT ck_reconciliation_calculation_payable_non_negative CHECK (proposed_payable_amount
        >= 0),
    CONSTRAINT ck_reconciliation_calculation_adjustment_consistent CHECK
        (approved_adjustment_amount = gross_commercial_amount - proposed_payable_amount),
    CONSTRAINT ck_reconciliation_calculation_snapshot_object CHECK
        (jsonb_typeof(source_snapshot) = 'object'),
    CONSTRAINT fk_reconciliation_calculation_organization FOREIGN KEY(organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_reconciliation_branch FOREIGN KEY(organization_id,
        branch_id, reconciliation_id) REFERENCES procurement.reconciliation (organization_id,
        branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_supplier_org FOREIGN KEY(organization_id,
        supplier_party_id) REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_contract_org FOREIGN KEY(organization_id,
        contract_id) REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_purchase_order_org FOREIGN KEY(organization_id,
        purchase_order_id) REFERENCES procurement.purchase_order (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_calculation_calculated_by FOREIGN KEY(calculated_by_id)
        REFERENCES iam."user" (id) ON DELETE RESTRICT
)
"""

_RECONCILIATION_LINE = """
CREATE TABLE procurement.reconciliation_line (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    calculation_id UUID NOT NULL,
    line_sequence INTEGER NOT NULL,
    line_type VARCHAR(24) NOT NULL,
    line_number INTEGER NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    contract_line_id UUID,
    purchase_order_line_id UUID,
    contracted_quantity NUMERIC(18, 3) NOT NULL,
    unit_id UUID NOT NULL,
    unit_code_snapshot VARCHAR(20) NOT NULL,
    unit_factor_snapshot NUMERIC(24, 12) NOT NULL,
    price_basis_quantity NUMERIC(18, 3) NOT NULL,
    price_basis_unit_id UUID NOT NULL,
    price_basis_unit_code_snapshot VARCHAR(20) NOT NULL,
    price_basis_unit_factor_snapshot NUMERIC(24, 12) NOT NULL,
    dimension_code VARCHAR(20) NOT NULL,
    unit_price NUMERIC(18, 6) NOT NULL,
    quantity_tolerance_percent NUMERIC(9, 6),
    currency VARCHAR(3) NOT NULL,
    contracted_quantity_kg NUMERIC(18, 12) NOT NULL,
    allowed_quantity_kg NUMERIC(18, 12) NOT NULL,
    weighed_quantity_kg NUMERIC(18, 12) NOT NULL,
    inspected_quantity_kg NUMERIC(18, 12) NOT NULL,
    accepted_physical_quantity_kg NUMERIC(18, 12) NOT NULL,
    posted_inventory_quantity_kg NUMERIC(18, 12) NOT NULL,
    commercial_payable_quantity_kg NUMERIC(18, 12) NOT NULL,
    quality_deduction_quantity_kg NUMERIC(18, 12) NOT NULL,
    remaining_contractual_quantity_kg NUMERIC(18, 12) NOT NULL,
    outstanding_quantity_kg NUMERIC(18, 12) NOT NULL,
    over_received_quantity_kg NUMERIC(18, 12) NOT NULL,
    reversed_quantity_kg NUMERIC(18, 12) NOT NULL,
    gross_commercial_amount NUMERIC(18, 2) NOT NULL,
    approved_adjustment_amount NUMERIC(18, 2) NOT NULL,
    proposed_payable_amount NUMERIC(18, 2) NOT NULL,
    pricing_snapshot JSONB NOT NULL,
    adjustment_snapshot JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reconciliation_line PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_line_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_line_calculation_sequence UNIQUE (calculation_id,
        line_sequence),
    CONSTRAINT ck_reconciliation_line_line_type_allowed CHECK (line_type IN
        ('purchase_order_line','contract_line')),
    CONSTRAINT ck_reconciliation_line_sequence_positive CHECK (line_sequence >= 1),
    CONSTRAINT ck_reconciliation_line_dimension_allowed CHECK (dimension_code = 'mass'),
    CONSTRAINT ck_reconciliation_line_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_reconciliation_line_contracted_positive CHECK (contracted_quantity > 0),
    CONSTRAINT ck_reconciliation_line_unit_factor_positive CHECK (unit_factor_snapshot > 0),
    CONSTRAINT ck_reconciliation_line_basis_quantity_positive CHECK (price_basis_quantity > 0),
    CONSTRAINT ck_reconciliation_line_basis_factor_positive CHECK
        (price_basis_unit_factor_snapshot > 0),
    CONSTRAINT ck_reconciliation_line_price_positive CHECK (unit_price > 0),
    CONSTRAINT ck_reconciliation_line_tolerance_allowed CHECK (quantity_tolerance_percent IS
        NULL OR (quantity_tolerance_percent >= 0 AND quantity_tolerance_percent <= 100)),
    CONSTRAINT ck_reconciliation_line_contracted_kg_positive CHECK (contracted_quantity_kg > 0),
    CONSTRAINT ck_reconciliation_line_allowed_kg_positive CHECK (allowed_quantity_kg > 0),
    CONSTRAINT ck_reconciliation_line_weighed_non_negative CHECK (weighed_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_inspected_non_negative CHECK (inspected_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_accepted_non_negative CHECK (accepted_physical_quantity_kg
        >= 0),
    CONSTRAINT ck_reconciliation_line_inventory_non_negative CHECK (posted_inventory_quantity_kg
        >= 0),
    CONSTRAINT ck_reconciliation_line_payable_qty_non_negative CHECK
        (commercial_payable_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_deduction_qty_non_negative CHECK
        (quality_deduction_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_payable_within_accepted CHECK
        (commercial_payable_quantity_kg <= accepted_physical_quantity_kg),
    CONSTRAINT ck_reconciliation_line_remaining_non_negative CHECK
        (remaining_contractual_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_outstanding_non_negative CHECK (outstanding_quantity_kg >=
        0),
    CONSTRAINT ck_reconciliation_line_over_received_non_negative CHECK
        (over_received_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_reversed_non_negative CHECK (reversed_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_line_gross_non_negative CHECK (gross_commercial_amount >= 0),
    CONSTRAINT ck_reconciliation_line_adjustment_non_negative CHECK (approved_adjustment_amount
        >= 0),
    CONSTRAINT ck_reconciliation_line_payable_non_negative CHECK (proposed_payable_amount >= 0),
    CONSTRAINT ck_reconciliation_line_adjustment_consistent CHECK (approved_adjustment_amount =
        gross_commercial_amount - proposed_payable_amount),
    CONSTRAINT ck_reconciliation_line_pricing_snapshot_object CHECK
        (jsonb_typeof(pricing_snapshot) = 'object'),
    CONSTRAINT ck_reconciliation_line_adjustment_snapshot_array CHECK
        (jsonb_typeof(adjustment_snapshot) = 'array'),
    CONSTRAINT fk_reconciliation_line_organization FOREIGN KEY(organization_id) REFERENCES
        org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_calculation_branch FOREIGN KEY(organization_id, branch_id,
        calculation_id) REFERENCES procurement.reconciliation_calculation (organization_id,
        branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_product_org FOREIGN KEY(organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_variant_org FOREIGN KEY(organization_id,
        product_variant_id) REFERENCES mdm.product_variant (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_line_contract_line_org FOREIGN KEY(organization_id,
        contract_line_id) REFERENCES procurement.contract_line (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_line_po_line_org FOREIGN KEY(organization_id,
        purchase_order_line_id) REFERENCES procurement.purchase_order_line (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_unit_org FOREIGN KEY(organization_id, unit_id) REFERENCES
        mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_line_basis_unit_org FOREIGN KEY(organization_id,
        price_basis_unit_id) REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE
        RESTRICT
)
"""

_RECONCILIATION_RECEIPT = """
CREATE TABLE procurement.reconciliation_receipt (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    calculation_id UUID NOT NULL,
    receipt_id UUID NOT NULL,
    receipt_number VARCHAR(64) NOT NULL,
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
    weighed_quantity_kg NUMERIC(18, 12) NOT NULL,
    accepted_physical_quantity_kg NUMERIC(18, 12) NOT NULL,
    posted_inventory_quantity_kg NUMERIC(18, 12) NOT NULL,
    commercial_payable_quantity_kg NUMERIC(18, 12) NOT NULL,
    quality_deduction_quantity_kg NUMERIC(18, 12) NOT NULL,
    source_evidence_valid BOOLEAN NOT NULL,
    source_snapshot JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reconciliation_receipt PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_receipt_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_receipt_calculation_receipt UNIQUE (calculation_id,
        receipt_id),
    CONSTRAINT ck_reconciliation_receipt_weighed_non_negative CHECK (weighed_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_receipt_accepted_non_negative CHECK
        (accepted_physical_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_receipt_inventory_non_negative CHECK
        (posted_inventory_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_receipt_payable_qty_non_negative CHECK
        (commercial_payable_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_receipt_deduction_qty_non_negative CHECK
        (quality_deduction_quantity_kg >= 0),
    CONSTRAINT ck_reconciliation_receipt_payable_within_accepted CHECK
        (commercial_payable_quantity_kg <= accepted_physical_quantity_kg),
    CONSTRAINT ck_reconciliation_receipt_snapshot_object CHECK (jsonb_typeof(source_snapshot) =
        'object'),
    CONSTRAINT fk_reconciliation_receipt_organization FOREIGN KEY(organization_id) REFERENCES
        org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_calculation_branch FOREIGN KEY(organization_id,
        branch_id, calculation_id) REFERENCES procurement.reconciliation_calculation
        (organization_id, branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_purchase_receipt_org FOREIGN KEY(organization_id,
        receipt_id) REFERENCES procurement.purchase_receipt (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_supplier_org FOREIGN KEY(organization_id,
        supplier_party_id) REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_product_org FOREIGN KEY(organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_variant_org FOREIGN KEY(organization_id,
        product_variant_id) REFERENCES mdm.product_variant (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_contract_org FOREIGN KEY(organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_receipt_purchase_order_org FOREIGN KEY(organization_id,
        purchase_order_id) REFERENCES procurement.purchase_order (organization_id, id) ON DELETE
        RESTRICT
)
"""

_RECONCILIATION_ADJUSTMENT = """
CREATE TABLE procurement.reconciliation_adjustment (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    calculation_id UUID NOT NULL,
    calculation_line_id UUID NOT NULL,
    receipt_id UUID NOT NULL,
    evaluation_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    rule_key VARCHAR(128) NOT NULL,
    policy_id UUID NOT NULL,
    policy_code VARCHAR(40) NOT NULL,
    policy_version INTEGER NOT NULL,
    policy_type VARCHAR(40) NOT NULL,
    parameter_id UUID,
    calculation_basis VARCHAR(32) NOT NULL,
    basis_quantity NUMERIC(18, 12) NOT NULL,
    deduction_quantity NUMERIC(18, 12) NOT NULL,
    explanation TEXT NOT NULL,
    affects VARCHAR(24) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reconciliation_adjustment PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_adjustment_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_adjustment_rule UNIQUE (calculation_id, receipt_id,
        sequence_no, rule_key),
    CONSTRAINT ck_reconciliation_adjustment_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT ck_reconciliation_adjustment_policy_version_positive CHECK (policy_version >= 1),
    CONSTRAINT ck_reconciliation_adjustment_basis_non_negative CHECK (basis_quantity >= 0),
    CONSTRAINT ck_reconciliation_adjustment_deduction_non_negative CHECK (deduction_quantity >=
        0),
    CONSTRAINT ck_reconciliation_adjustment_rule_key_not_empty CHECK (length(rule_key) > 0),
    CONSTRAINT ck_reconciliation_adjustment_affects_allowed CHECK (affects IN
        ('commercial_quantity','both')),
    CONSTRAINT fk_reconciliation_adjustment_organization FOREIGN KEY(organization_id) REFERENCES
        org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_calculation_branch FOREIGN KEY(organization_id,
        branch_id, calculation_id) REFERENCES procurement.reconciliation_calculation
        (organization_id, branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_line_org FOREIGN KEY(organization_id,
        calculation_line_id) REFERENCES procurement.reconciliation_line (organization_id, id) ON
        DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_receipt_org FOREIGN KEY(organization_id, receipt_id)
        REFERENCES procurement.purchase_receipt (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_evaluation_org FOREIGN KEY(organization_id,
        evaluation_id) REFERENCES procurement.quality_evaluation (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_reconciliation_adjustment_policy_org FOREIGN KEY(organization_id, policy_id)
        REFERENCES procurement.deduction_policy (organization_id, id) ON DELETE RESTRICT
)
"""

_RECONCILIATION_DISCREPANCY = """
CREATE TABLE procurement.reconciliation_discrepancy (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    reconciliation_id UUID NOT NULL,
    calculation_id UUID NOT NULL,
    calculation_line_id UUID,
    source_receipt_id UUID,
    discrepancy_key VARCHAR(200) NOT NULL,
    discrepancy_type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    description TEXT NOT NULL,
    expected_value TEXT,
    actual_value TEXT,
    difference TEXT,
    value_unit VARCHAR(20),
    status VARCHAR(16) DEFAULT 'open' NOT NULL,
    resolution_reason TEXT,
    resolution_evidence_reference VARCHAR(255),
    resolved_at TIMESTAMP WITH TIME ZONE,
    resolved_by_id UUID,
    superseded_at TIMESTAMP WITH TIME ZONE,
    superseded_by_calculation_id UUID,
    version INTEGER DEFAULT '0' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reconciliation_discrepancy PRIMARY KEY (id),
    CONSTRAINT uq_reconciliation_discrepancy_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_reconciliation_discrepancy_key UNIQUE (calculation_id, discrepancy_key),
    CONSTRAINT ck_reconciliation_discrepancy_key_not_empty CHECK (length(discrepancy_key) > 0),
    CONSTRAINT ck_reconciliation_discrepancy_type_allowed CHECK (discrepancy_type IN
        ('under_receipt',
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
'receipt_line_mismatch')),
    CONSTRAINT ck_reconciliation_discrepancy_severity_allowed CHECK (severity IN
        ('info','warning','blocking')),
    CONSTRAINT ck_reconciliation_discrepancy_status_allowed CHECK (status IN
        ('open','resolved','superseded')),
    CONSTRAINT ck_reconciliation_discrepancy_description_not_empty CHECK (length(description) >
        0),
    CONSTRAINT ck_reconciliation_discrepancy_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_reconciliation_discrepancy_resolved_fields CHECK (status <> 'resolved' OR
        (resolved_at IS NOT NULL AND resolved_by_id IS NOT NULL AND resolution_reason IS NOT
        NULL)),
    CONSTRAINT ck_reconciliation_discrepancy_resolved_only_resolved CHECK (status = 'resolved'
        OR (resolved_at IS NULL AND resolved_by_id IS NULL AND resolution_reason IS NULL AND
        resolution_evidence_reference IS NULL)),
    CONSTRAINT ck_reconciliation_discrepancy_superseded_fields CHECK (status <> 'superseded' OR
        (superseded_at IS NOT NULL AND superseded_by_calculation_id IS NOT NULL)),
    CONSTRAINT ck_reconciliation_discrepancy_superseded_only_superseded CHECK (status =
        'superseded' OR (superseded_at IS NULL AND superseded_by_calculation_id IS NULL)),
    CONSTRAINT fk_reconciliation_discrepancy_organization FOREIGN KEY(organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_reconciliation_branch FOREIGN KEY(organization_id,
        branch_id, reconciliation_id) REFERENCES procurement.reconciliation (organization_id,
        branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_calculation_branch FOREIGN KEY(organization_id,
        branch_id, calculation_id) REFERENCES procurement.reconciliation_calculation
        (organization_id, branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_line_org FOREIGN KEY(organization_id,
        calculation_line_id) REFERENCES procurement.reconciliation_line (organization_id, id) ON
        DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_receipt_org FOREIGN KEY(organization_id,
        source_receipt_id) REFERENCES procurement.purchase_receipt (organization_id, id) ON
        DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_superseded_calc_org FOREIGN KEY(organization_id,
        superseded_by_calculation_id) REFERENCES procurement.reconciliation_calculation
        (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_discrepancy_resolved_by FOREIGN KEY(resolved_by_id) REFERENCES
        iam."user" (id) ON DELETE RESTRICT
)
"""

_SETTLEMENT_PREPARATION = """
CREATE TABLE procurement.settlement_preparation (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    preparation_number VARCHAR(64) NOT NULL,
    reconciliation_id UUID NOT NULL,
    calculation_id UUID NOT NULL,
    supplier_party_id UUID NOT NULL,
    contract_id UUID,
    purchase_order_id UUID,
    currency VARCHAR(3) NOT NULL,
    status VARCHAR(16) DEFAULT 'prepared' NOT NULL,
    gross_commercial_amount NUMERIC(18, 2) NOT NULL,
    approved_adjustment_amount NUMERIC(18, 2) NOT NULL,
    proposed_payable_amount NUMERIC(18, 2) NOT NULL,
    approved_at TIMESTAMP WITH TIME ZONE NOT NULL,
    approved_by_id UUID NOT NULL,
    supporting_snapshot JSONB NOT NULL,
    notes TEXT,
    prepared_at TIMESTAMP WITH TIME ZONE NOT NULL,
    prepared_by_id UUID NOT NULL,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    version INTEGER DEFAULT '0' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_settlement_preparation PRIMARY KEY (id),
    CONSTRAINT uq_settlement_preparation_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_settlement_preparation_org_number UNIQUE (organization_id,
        preparation_number),
    CONSTRAINT ck_settlement_preparation_number_not_empty CHECK (length(preparation_number) >
        0),
    CONSTRAINT ck_settlement_preparation_status_allowed CHECK (status IN
        ('prepared','cancelled')),
    CONSTRAINT ck_settlement_preparation_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_settlement_preparation_gross_non_negative CHECK (gross_commercial_amount >=
        0),
    CONSTRAINT ck_settlement_preparation_adjustment_non_negative CHECK
        (approved_adjustment_amount >= 0),
    CONSTRAINT ck_settlement_preparation_payable_non_negative CHECK (proposed_payable_amount >=
        0),
    CONSTRAINT ck_settlement_preparation_adjustment_consistent CHECK (approved_adjustment_amount
        = gross_commercial_amount - proposed_payable_amount),
    CONSTRAINT ck_settlement_preparation_snapshot_object CHECK
        (jsonb_typeof(supporting_snapshot) = 'object'),
    CONSTRAINT ck_settlement_preparation_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_settlement_preparation_cancelled_pair CHECK ((cancelled_at IS NULL) =
        (cancelled_by_id IS NULL)),
    CONSTRAINT ck_settlement_preparation_cancelled_fields CHECK (status <> 'cancelled' OR
        (cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL AND cancel_reason IS NOT
        NULL)),
    CONSTRAINT ck_settlement_preparation_cancel_only_cancelled CHECK (status = 'cancelled' OR
        (cancelled_at IS NULL AND cancelled_by_id IS NULL AND cancel_reason IS NULL)),
    CONSTRAINT fk_settlement_preparation_organization FOREIGN KEY(organization_id) REFERENCES
        org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_branch_org FOREIGN KEY(organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_reconciliation_branch FOREIGN KEY(organization_id,
        branch_id, reconciliation_id) REFERENCES procurement.reconciliation (organization_id,
        branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_calculation_branch FOREIGN KEY(organization_id,
        branch_id, calculation_id) REFERENCES procurement.reconciliation_calculation
        (organization_id, branch_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_supplier_org FOREIGN KEY(organization_id,
        supplier_party_id) REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_contract_org FOREIGN KEY(organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_purchase_order_org FOREIGN KEY(organization_id,
        purchase_order_id) REFERENCES procurement.purchase_order (organization_id, id) ON DELETE
        RESTRICT,
    CONSTRAINT fk_settlement_preparation_approved_by FOREIGN KEY(approved_by_id) REFERENCES
        iam."user" (id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_prepared_by FOREIGN KEY(prepared_by_id) REFERENCES
        iam."user" (id) ON DELETE RESTRICT,
    CONSTRAINT fk_settlement_preparation_cancelled_by FOREIGN KEY(cancelled_by_id) REFERENCES
        iam."user" (id) ON DELETE RESTRICT
)
"""

_INDEXES = """
CREATE INDEX ix_reconciliation_org_branch_status ON procurement.reconciliation (organization_id,
branch_id, status);
CREATE INDEX ix_reconciliation_org_contract ON procurement.reconciliation (organization_id,
contract_id);
CREATE INDEX ix_reconciliation_org_date ON procurement.reconciliation (organization_id,
reconciliation_date);
CREATE INDEX ix_reconciliation_org_purchase_order ON procurement.reconciliation
(organization_id, purchase_order_id);
CREATE INDEX ix_reconciliation_org_status ON procurement.reconciliation (organization_id,
status);
CREATE INDEX ix_reconciliation_org_supplier ON procurement.reconciliation (organization_id,
supplier_party_id);
CREATE UNIQUE INDEX uq_reconciliation_active_contract ON procurement.reconciliation
(organization_id, contract_id) WHERE scope_type = 'contract' AND status IN
('draft','calculated','approved');
CREATE UNIQUE INDEX uq_reconciliation_active_po ON procurement.reconciliation (organization_id,
purchase_order_id) WHERE scope_type = 'purchase_order' AND status IN
('draft','calculated','approved');
CREATE UNIQUE INDEX uq_reconciliation_superseded_by ON procurement.reconciliation
(organization_id, superseded_by_reconciliation_id) WHERE superseded_by_reconciliation_id IS NOT
NULL;
CREATE INDEX ix_reconciliation_calculation_org_created ON procurement.reconciliation_calculation
(organization_id, calculated_at);
CREATE INDEX ix_reconciliation_line_contract_line ON procurement.reconciliation_line
(organization_id, contract_line_id);
CREATE INDEX ix_reconciliation_line_org_product ON procurement.reconciliation_line
(organization_id, product_id);
CREATE INDEX ix_reconciliation_line_po_line ON procurement.reconciliation_line (organization_id,
purchase_order_line_id);
CREATE INDEX ix_reconciliation_receipt_org_po_line ON procurement.reconciliation_receipt
(organization_id, purchase_order_line_id);
CREATE INDEX ix_reconciliation_receipt_org_receipt ON procurement.reconciliation_receipt
(organization_id, receipt_id);
CREATE INDEX ix_reconciliation_adjustment_org_receipt ON procurement.reconciliation_adjustment
(organization_id, receipt_id);
CREATE INDEX ix_reconciliation_discrepancy_org_calculation_severity ON
procurement.reconciliation_discrepancy (organization_id, calculation_id, severity);
CREATE INDEX ix_reconciliation_discrepancy_org_receipt ON procurement.reconciliation_discrepancy
(organization_id, source_receipt_id);
CREATE INDEX ix_reconciliation_discrepancy_org_reconciliation_status ON
procurement.reconciliation_discrepancy (organization_id, reconciliation_id, status);
CREATE INDEX ix_settlement_preparation_org_contract ON procurement.settlement_preparation
(organization_id, contract_id);
CREATE INDEX ix_settlement_preparation_org_prepared ON procurement.settlement_preparation
(organization_id, prepared_at);
CREATE INDEX ix_settlement_preparation_org_purchase_order ON procurement.settlement_preparation
(organization_id, purchase_order_id);
CREATE INDEX ix_settlement_preparation_org_reconciliation ON procurement.settlement_preparation
(organization_id, reconciliation_id);
CREATE INDEX ix_settlement_preparation_org_status ON procurement.settlement_preparation
(organization_id, status);
CREATE INDEX ix_settlement_preparation_org_supplier ON procurement.settlement_preparation
(organization_id, supplier_party_id);
CREATE UNIQUE INDEX uq_settlement_preparation_active_calculation ON
procurement.settlement_preparation (organization_id, calculation_id) WHERE status = 'prepared';
CREATE UNIQUE INDEX uq_settlement_preparation_active_reconciliation ON
procurement.settlement_preparation (organization_id, reconciliation_id) WHERE status =
'prepared';
"""

_ADD_APPROVED_CALCULATION_FK = """
ALTER TABLE procurement.reconciliation
    ADD CONSTRAINT fk_reconciliation_approved_calculation_org
    FOREIGN KEY (organization_id, approved_calculation_id)
    REFERENCES procurement.reconciliation_calculation (organization_id, id)
    ON DELETE RESTRICT
"""

_DROP_APPROVED_CALCULATION_FK = """
ALTER TABLE procurement.reconciliation
    DROP CONSTRAINT IF EXISTS fk_reconciliation_approved_calculation_org
"""

_DOCUMENT_SEQUENCE_DROP = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

_DOCUMENT_SEQUENCE_ADD = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN
           ('contract','purchase_order','gate_entry','weighbridge_ticket',
            'quality_inspection','purchase_receipt','reconciliation',
            'settlement_preparation'))
"""

_DOCUMENT_SEQUENCE_RESTORE = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

_DOCUMENT_SEQUENCE_RESTORE_ADD = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN
           ('contract','purchase_order','gate_entry','weighbridge_ticket',
            'quality_inspection','purchase_receipt'))
"""

_SNAPSHOT_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_snapshot_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'procurement.reconciliation_snapshot_immutable'
        USING ERRCODE = '23514';
END;
$$;
"""

_RECONCILIATION_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.reconciliation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.reconciliation_number IS DISTINCT FROM OLD.reconciliation_number
       OR NEW.scope_type IS DISTINCT FROM OLD.scope_type
       OR NEW.supplier_party_id IS DISTINCT FROM OLD.supplier_party_id
       OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM OLD.purchase_order_id
       OR NEW.currency IS DISTINCT FROM OLD.currency
       OR NEW.reconciliation_date IS DISTINCT FROM OLD.reconciliation_date
       OR NEW.notes IS DISTINCT FROM OLD.notes
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id THEN
        RAISE EXCEPTION 'procurement.reconciliation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status IN ('cancelled','superseded') THEN
        RAISE EXCEPTION 'procurement.reconciliation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'draft'
       AND NEW.status NOT IN ('draft','calculated','cancelled') THEN
        RAISE EXCEPTION 'procurement.reconciliation_transition_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'calculated'
       AND NEW.status NOT IN ('calculated','approved','cancelled') THEN
        RAISE EXCEPTION 'procurement.reconciliation_transition_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'approved'
       AND NEW.status NOT IN ('approved','superseded') THEN
        RAISE EXCEPTION 'procurement.reconciliation_transition_invalid'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.approved_at IS NOT NULL
       AND (NEW.approved_at IS DISTINCT FROM OLD.approved_at
            OR NEW.approved_by_id IS DISTINCT FROM OLD.approved_by_id
            OR NEW.approved_calculation_id
               IS DISTINCT FROM OLD.approved_calculation_id) THEN
        RAISE EXCEPTION 'procurement.reconciliation_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_DISCREPANCY_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.reconciliation_discrepancy_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.reconciliation_id IS DISTINCT FROM OLD.reconciliation_id
       OR NEW.calculation_id IS DISTINCT FROM OLD.calculation_id
       OR NEW.calculation_line_id IS DISTINCT FROM OLD.calculation_line_id
       OR NEW.source_receipt_id IS DISTINCT FROM OLD.source_receipt_id
       OR NEW.discrepancy_key IS DISTINCT FROM OLD.discrepancy_key
       OR NEW.discrepancy_type IS DISTINCT FROM OLD.discrepancy_type
       OR NEW.severity IS DISTINCT FROM OLD.severity
       OR NEW.description IS DISTINCT FROM OLD.description
       OR NEW.expected_value IS DISTINCT FROM OLD.expected_value
       OR NEW.actual_value IS DISTINCT FROM OLD.actual_value
       OR NEW.difference IS DISTINCT FROM OLD.difference
       OR NEW.value_unit IS DISTINCT FROM OLD.value_unit
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'procurement.reconciliation_discrepancy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF NEW.status = 'resolved' THEN
        IF NEW.resolved_at IS NULL OR NEW.resolved_by_id IS NULL
           OR NEW.resolution_reason IS NULL
           OR NEW.superseded_at IS NOT NULL
           OR NEW.superseded_by_calculation_id IS NOT NULL THEN
            RAISE EXCEPTION 'procurement.discrepancy_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'superseded' THEN
        IF NEW.superseded_at IS NULL
           OR NEW.superseded_by_calculation_id IS NULL
           OR NEW.resolved_at IS NOT NULL
           OR NEW.resolved_by_id IS NOT NULL
           OR NEW.resolution_reason IS NOT NULL
           OR NEW.resolution_evidence_reference IS NOT NULL THEN
            RAISE EXCEPTION 'procurement.discrepancy_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'procurement.discrepancy_transition_invalid'
        USING ERRCODE = '23514';
END;
$$;
"""

_SETTLEMENT_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION procurement.settlement_preparation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.settlement_preparation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status <> 'prepared' THEN
        RAISE EXCEPTION 'procurement.settlement_preparation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.preparation_number IS DISTINCT FROM OLD.preparation_number
       OR NEW.reconciliation_id IS DISTINCT FROM OLD.reconciliation_id
       OR NEW.calculation_id IS DISTINCT FROM OLD.calculation_id
       OR NEW.supplier_party_id IS DISTINCT FROM OLD.supplier_party_id
       OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
       OR NEW.purchase_order_id IS DISTINCT FROM OLD.purchase_order_id
       OR NEW.currency IS DISTINCT FROM OLD.currency
       OR NEW.gross_commercial_amount
          IS DISTINCT FROM OLD.gross_commercial_amount
       OR NEW.approved_adjustment_amount
          IS DISTINCT FROM OLD.approved_adjustment_amount
       OR NEW.proposed_payable_amount
          IS DISTINCT FROM OLD.proposed_payable_amount
       OR NEW.approved_at IS DISTINCT FROM OLD.approved_at
       OR NEW.approved_by_id IS DISTINCT FROM OLD.approved_by_id
       OR NEW.supporting_snapshot IS DISTINCT FROM OLD.supporting_snapshot
       OR NEW.notes IS DISTINCT FROM OLD.notes
       OR NEW.prepared_at IS DISTINCT FROM OLD.prepared_at
       OR NEW.prepared_by_id IS DISTINCT FROM OLD.prepared_by_id
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'procurement.settlement_preparation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF NEW.status = 'cancelled' THEN
        IF NEW.cancelled_at IS NULL OR NEW.cancelled_by_id IS NULL
           OR NEW.cancel_reason IS NULL THEN
            RAISE EXCEPTION 'procurement.settlement_preparation_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'procurement.settlement_preparation_transition_invalid'
        USING ERRCODE = '23514';
END;
$$;
"""

_GUARD_TRIGGERS = """
CREATE TRIGGER trg_reconciliation_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_guard();

CREATE TRIGGER trg_reconciliation_calculation_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation_calculation
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_snapshot_guard();

CREATE TRIGGER trg_reconciliation_line_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation_line
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_snapshot_guard();

CREATE TRIGGER trg_reconciliation_receipt_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation_receipt
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_snapshot_guard();

CREATE TRIGGER trg_reconciliation_adjustment_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation_adjustment
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_snapshot_guard();

CREATE TRIGGER trg_reconciliation_discrepancy_guard
BEFORE UPDATE OR DELETE ON procurement.reconciliation_discrepancy
FOR EACH ROW EXECUTE FUNCTION procurement.reconciliation_discrepancy_guard();

CREATE TRIGGER trg_settlement_preparation_guard
BEFORE UPDATE OR DELETE ON procurement.settlement_preparation
FOR EACH ROW EXECUTE FUNCTION procurement.settlement_preparation_guard();
"""

_DROP_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_settlement_preparation_guard
    ON procurement.settlement_preparation;
DROP TRIGGER IF EXISTS trg_reconciliation_discrepancy_guard
    ON procurement.reconciliation_discrepancy;
DROP TRIGGER IF EXISTS trg_reconciliation_adjustment_guard
    ON procurement.reconciliation_adjustment;
DROP TRIGGER IF EXISTS trg_reconciliation_receipt_guard
    ON procurement.reconciliation_receipt;
DROP TRIGGER IF EXISTS trg_reconciliation_line_guard
    ON procurement.reconciliation_line;
DROP TRIGGER IF EXISTS trg_reconciliation_calculation_guard
    ON procurement.reconciliation_calculation;
DROP TRIGGER IF EXISTS trg_reconciliation_guard
    ON procurement.reconciliation;
"""

_DROP_FUNCTIONS = """
DROP FUNCTION IF EXISTS procurement.settlement_preparation_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_discrepancy_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_guard();
DROP FUNCTION IF EXISTS procurement.reconciliation_snapshot_guard();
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
        "01936f00-0000-7000-8000-0000000007a1",
        "procurement:reconciliations.read",
        "List and view procurement reconciliations, breakdowns, and discrepancies.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a2",
        "procurement:reconciliations.create",
        "Create draft procurement reconciliations from commitments.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a3",
        "procurement:reconciliations.calculate",
        "Calculate and recalculate procurement reconciliation snapshots.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a4",
        "procurement:reconciliations.resolve_discrepancy",
        "Resolve open reconciliation discrepancies with a reason.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a5",
        "procurement:reconciliations.approve",
        "Approve calculated procurement reconciliations.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a6",
        "procurement:reconciliations.cancel",
        "Cancel draft or calculated procurement reconciliations with a reason.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a7",
        "procurement:reconciliations.supersede",
        "Supersede an approved procurement reconciliation with a new draft.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a8",
        "procurement:settlement_preparations.read",
        "List and view settlement preparation records and supplier summaries.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007a9",
        "procurement:settlement_preparations.prepare",
        "Prepare idempotent supplier settlement preparation records.",
    ),
    (
        "01936f00-0000-7000-8000-0000000007aa",
        "procurement:settlement_preparations.cancel",
        "Cancel prepared settlement preparation records with a reason.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text(_DOCUMENT_SEQUENCE_DROP))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_ADD))
    op.execute(sa.text(_RECONCILIATION))
    op.execute(sa.text(_RECONCILIATION_CALCULATION))
    op.execute(sa.text(_ADD_APPROVED_CALCULATION_FK))
    op.execute(sa.text(_RECONCILIATION_LINE))
    op.execute(sa.text(_RECONCILIATION_RECEIPT))
    op.execute(sa.text(_RECONCILIATION_ADJUSTMENT))
    op.execute(sa.text(_RECONCILIATION_DISCREPANCY))
    op.execute(sa.text(_SETTLEMENT_PREPARATION))
    op.execute(sa.text(_INDEXES))
    op.execute(sa.text(_SNAPSHOT_GUARD_FUNCTION))
    op.execute(sa.text(_RECONCILIATION_GUARD_FUNCTION))
    op.execute(sa.text(_DISCREPANCY_GUARD_FUNCTION))
    op.execute(sa.text(_SETTLEMENT_GUARD_FUNCTION))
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
        bind.execute(
            sa.text("DELETE FROM iam.permission WHERE code = :code"),
            {"code": code},
        )
    op.execute(sa.text(_DROP_TRIGGERS))
    op.execute(sa.text(_DROP_FUNCTIONS))
    op.execute(sa.text("DROP TABLE procurement.settlement_preparation"))
    op.execute(sa.text("DROP TABLE procurement.reconciliation_discrepancy"))
    op.execute(sa.text("DROP TABLE procurement.reconciliation_adjustment"))
    op.execute(sa.text("DROP TABLE procurement.reconciliation_receipt"))
    op.execute(sa.text("DROP TABLE procurement.reconciliation_line"))
    op.execute(sa.text(_DROP_APPROVED_CALCULATION_FK))
    op.execute(sa.text("DROP TABLE procurement.reconciliation_calculation"))
    op.execute(sa.text("DROP TABLE procurement.reconciliation"))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_RESTORE))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_RESTORE_ADD))
