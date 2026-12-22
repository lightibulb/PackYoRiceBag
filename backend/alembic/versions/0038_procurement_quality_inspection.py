"""quality parameters, specifications, policies, inspections, and decisions (P3.3)

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-22

Creates the procurement quality evidence and commercial deduction foundation.
No purchase receipts, inventory movements, supplier payables, or accounting
postings are created here. Physical net load remains P3.2 evidence; a quality
decision is acceptance evidence only.

Permission seeds are frozen literals (no runtime imports, no id generator) and
grant nothing to roles; org_admin receives them through the non-platform prefix.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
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
            'quality_inspection'))
"""

_QUALITY_PARAMETER = """
CREATE TABLE procurement.quality_parameter (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    code VARCHAR(40) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    value_kind VARCHAR(20) NOT NULL DEFAULT 'percentage',
    min_value NUMERIC(9,6) NOT NULL DEFAULT 0,
    max_value NUMERIC(9,6) NOT NULL DEFAULT 100,
    decimal_places INTEGER NOT NULL DEFAULT 6,
    measurement_method VARCHAR(64),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_parameter PRIMARY KEY (id),
    CONSTRAINT uq_quality_parameter_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_parameter_org_code UNIQUE (organization_id, code),
    CONSTRAINT ck_quality_parameter_value_kind_allowed
        CHECK (value_kind = 'percentage'),
    CONSTRAINT ck_quality_parameter_code_not_empty CHECK (length(code) > 0),
    CONSTRAINT ck_quality_parameter_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT ck_quality_parameter_range_allowed
        CHECK (min_value >= 0 AND max_value <= 100 AND min_value <= max_value),
    CONSTRAINT ck_quality_parameter_decimal_places_allowed
        CHECK (decimal_places >= 0 AND decimal_places <= 6),
    CONSTRAINT fk_quality_parameter_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_parameter_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_parameter_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_DEDUCTION_POLICY = """
CREATE TABLE procurement.deduction_policy (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID,
    code VARCHAR(40) NOT NULL,
    policy_version INTEGER NOT NULL,
    description TEXT,
    policy_type VARCHAR(40) NOT NULL,
    parameter_id UUID,
    reference_value NUMERIC(9,6),
    calculation_basis VARCHAR(32) NOT NULL,
    fixed_mass_kg NUMERIC(18,12),
    tare_per_package_kg NUMERIC(18,12),
    rounding_scale INTEGER NOT NULL DEFAULT 12,
    rounding_mode VARCHAR(16) NOT NULL DEFAULT 'half_even',
    affects VARCHAR(24) NOT NULL DEFAULT 'commercial_quantity',
    effective_from DATE NOT NULL,
    effective_to DATE,
    status VARCHAR(16) NOT NULL DEFAULT 'draft',
    approved_at TIMESTAMPTZ,
    approved_by_id UUID,
    activated_at TIMESTAMPTZ,
    activated_by_id UUID,
    retired_at TIMESTAMPTZ,
    retired_by_id UUID,
    retire_reason TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_deduction_policy PRIMARY KEY (id),
    CONSTRAINT uq_deduction_policy_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_deduction_policy_org_code_version
        UNIQUE (organization_id, code, policy_version),
    CONSTRAINT ck_deduction_policy_code_not_empty CHECK (length(code) > 0),
    CONSTRAINT ck_deduction_policy_policy_version_positive CHECK (policy_version >= 1),
    CONSTRAINT ck_deduction_policy_policy_type_allowed
        CHECK (policy_type IN ('no_deduction','moisture_direct_percentage_point',
                               'dry_matter_equivalent','impurity_percentage',
                               'fixed_mass_deduction','packaging_tare')),
    CONSTRAINT ck_deduction_policy_basis_allowed
        CHECK (calculation_basis IN ('original_net_load','remaining_after_previous')),
    CONSTRAINT ck_deduction_policy_status_allowed
        CHECK (status IN ('draft','approved','active','retired')),
    CONSTRAINT ck_deduction_policy_affects_allowed
        CHECK (affects IN ('commercial_quantity','both')),
    CONSTRAINT ck_deduction_policy_rounding_scale_allowed
        CHECK (rounding_scale >= 0 AND rounding_scale <= 12),
    CONSTRAINT ck_deduction_policy_rounding_mode_allowed
        CHECK (rounding_mode = 'half_even'),
    CONSTRAINT ck_deduction_policy_reference_allowed
        CHECK (reference_value IS NULL OR
               (reference_value >= 0 AND reference_value <= 100)),
    CONSTRAINT ck_deduction_policy_fixed_mass_positive
        CHECK (fixed_mass_kg IS NULL OR fixed_mass_kg > 0),
    CONSTRAINT ck_deduction_policy_tare_positive
        CHECK (tare_per_package_kg IS NULL OR tare_per_package_kg > 0),
    CONSTRAINT ck_deduction_policy_effective_order
        CHECK (effective_to IS NULL OR effective_from <= effective_to),
    CONSTRAINT ck_deduction_policy_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_deduction_policy_approved_pair
        CHECK ((approved_at IS NULL) = (approved_by_id IS NULL)),
    CONSTRAINT ck_deduction_policy_activated_pair
        CHECK ((activated_at IS NULL) = (activated_by_id IS NULL)),
    CONSTRAINT ck_deduction_policy_retired_pair
        CHECK ((retired_at IS NULL) = (retired_by_id IS NULL)),
    CONSTRAINT ck_deduction_policy_retired_fields
        CHECK (status <> 'retired' OR
               (retired_at IS NOT NULL AND retired_by_id IS NOT NULL)),
    CONSTRAINT fk_deduction_policy_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_parameter_org
        FOREIGN KEY (organization_id, parameter_id)
        REFERENCES procurement.quality_parameter (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_approved_by FOREIGN KEY (approved_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_activated_by FOREIGN KEY (activated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_deduction_policy_retired_by FOREIGN KEY (retired_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_QUALITY_SPECIFICATION = """
CREATE TABLE procurement.quality_specification (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID,
    code VARCHAR(40) NOT NULL,
    spec_version INTEGER NOT NULL,
    description TEXT,
    contract_id UUID,
    product_id UUID,
    packaging_policy_id UUID,
    effective_from DATE NOT NULL,
    effective_to DATE,
    status VARCHAR(16) NOT NULL DEFAULT 'draft',
    approved_at TIMESTAMPTZ,
    approved_by_id UUID,
    activated_at TIMESTAMPTZ,
    activated_by_id UUID,
    retired_at TIMESTAMPTZ,
    retired_by_id UUID,
    retire_reason TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_specification PRIMARY KEY (id),
    CONSTRAINT uq_quality_specification_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_specification_org_code_version
        UNIQUE (organization_id, code, spec_version),
    CONSTRAINT ck_quality_specification_code_not_empty CHECK (length(code) > 0),
    CONSTRAINT ck_quality_specification_spec_version_positive CHECK (spec_version >= 1),
    CONSTRAINT ck_quality_specification_status_allowed
        CHECK (status IN ('draft','approved','active','retired')),
    CONSTRAINT ck_quality_specification_effective_order
        CHECK (effective_to IS NULL OR effective_from <= effective_to),
    CONSTRAINT ck_quality_specification_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_quality_specification_approved_pair
        CHECK ((approved_at IS NULL) = (approved_by_id IS NULL)),
    CONSTRAINT ck_quality_specification_activated_pair
        CHECK ((activated_at IS NULL) = (activated_by_id IS NULL)),
    CONSTRAINT ck_quality_specification_retired_pair
        CHECK ((retired_at IS NULL) = (retired_by_id IS NULL)),
    CONSTRAINT ck_quality_specification_retired_fields
        CHECK (status <> 'retired' OR
               (retired_at IS NOT NULL AND retired_by_id IS NOT NULL)),
    CONSTRAINT fk_quality_specification_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_packaging_policy_org
        FOREIGN KEY (organization_id, packaging_policy_id)
        REFERENCES procurement.deduction_policy (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_approved_by FOREIGN KEY (approved_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_activated_by FOREIGN KEY (activated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_specification_retired_by FOREIGN KEY (retired_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_QUALITY_REQUIREMENT = """
CREATE TABLE procurement.quality_specification_requirement (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    specification_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    parameter_id UUID NOT NULL,
    reference_value NUMERIC(9,6),
    min_acceptable NUMERIC(9,6),
    max_acceptable NUMERIC(9,6),
    warning_threshold NUMERIC(9,6),
    rejection_threshold NUMERIC(9,6),
    required BOOLEAN NOT NULL DEFAULT true,
    deduction_policy_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_specification_requirement PRIMARY KEY (id),
    CONSTRAINT uq_quality_specification_requirement_org_id
        UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_specification_requirement_sequence
        UNIQUE (specification_id, sequence_no),
    CONSTRAINT uq_quality_specification_requirement_parameter
        UNIQUE (specification_id, parameter_id),
    CONSTRAINT ck_quality_specification_requirement_sequence_positive
        CHECK (sequence_no >= 1),
    CONSTRAINT ck_quality_specification_requirement_reference_allowed
        CHECK (reference_value IS NULL OR
               (reference_value >= 0 AND reference_value <= 100)),
    CONSTRAINT ck_quality_specification_requirement_min_allowed
        CHECK (min_acceptable IS NULL OR
               (min_acceptable >= 0 AND min_acceptable <= 100)),
    CONSTRAINT ck_quality_specification_requirement_max_allowed
        CHECK (max_acceptable IS NULL OR
               (max_acceptable >= 0 AND max_acceptable <= 100)),
    CONSTRAINT ck_quality_specification_requirement_warning_allowed
        CHECK (warning_threshold IS NULL OR
               (warning_threshold >= 0 AND warning_threshold <= 100)),
    CONSTRAINT ck_quality_specification_requirement_rejection_allowed
        CHECK (rejection_threshold IS NULL OR
               (rejection_threshold >= 0 AND rejection_threshold <= 100)),
    CONSTRAINT ck_quality_specification_requirement_range_order
        CHECK (min_acceptable IS NULL OR max_acceptable IS NULL OR
               min_acceptable <= max_acceptable),
    CONSTRAINT ck_quality_specification_requirement_rejection_order
        CHECK (max_acceptable IS NULL OR rejection_threshold IS NULL OR
               rejection_threshold >= max_acceptable),
    CONSTRAINT fk_quality_requirement_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_requirement_specification_org
        FOREIGN KEY (organization_id, specification_id)
        REFERENCES procurement.quality_specification (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_requirement_parameter_org
        FOREIGN KEY (organization_id, parameter_id)
        REFERENCES procurement.quality_parameter (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_requirement_policy_org
        FOREIGN KEY (organization_id, deduction_policy_id)
        REFERENCES procurement.deduction_policy (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_requirement_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_requirement_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_QUALITY_INSPECTION = """
CREATE TABLE procurement.quality_inspection (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    inspection_number VARCHAR(64) NOT NULL,
    gate_entry_id UUID NOT NULL,
    weighbridge_ticket_id UUID NOT NULL,
    supplier_party_id UUID,
    product_id UUID,
    product_variant_id UUID,
    contract_id UUID,
    purchase_order_id UUID,
    purchase_order_line_id UUID,
    specification_id UUID NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'draft',
    inspection_date DATE NOT NULL,
    inspected_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    inspection_method VARCHAR(64),
    designated_sample_id UUID,
    current_evaluation_id UUID,
    reinspects_inspection_id UUID,
    reinspection_reason TEXT,
    superseded_by_inspection_id UUID,
    superseded_at TIMESTAMPTZ,
    voided_at TIMESTAMPTZ,
    voided_by_id UUID,
    void_reason TEXT,
    finalized_at TIMESTAMPTZ,
    finalized_by_id UUID,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_inspection PRIMARY KEY (id),
    CONSTRAINT uq_quality_inspection_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_inspection_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_quality_inspection_org_number
        UNIQUE (organization_id, inspection_number),
    CONSTRAINT ck_quality_inspection_status_allowed
        CHECK (status IN ('draft','sampling','ready_for_evaluation','evaluated',
                          'pending_review','finalized','superseded','voided')),
    CONSTRAINT ck_quality_inspection_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_quality_inspection_reinspection_reason_required
        CHECK (reinspects_inspection_id IS NULL OR
               (reinspection_reason IS NOT NULL AND length(reinspection_reason) > 0)),
    CONSTRAINT ck_quality_inspection_superseded_fields
        CHECK (status <> 'superseded' OR
               (superseded_by_inspection_id IS NOT NULL AND superseded_at IS NOT NULL)),
    CONSTRAINT ck_quality_inspection_void_fields
        CHECK (status <> 'voided' OR
               (voided_at IS NOT NULL AND voided_by_id IS NOT NULL
                AND void_reason IS NOT NULL)),
    CONSTRAINT ck_quality_inspection_finalized_fields
        CHECK (status <> 'finalized' OR
               (finalized_at IS NOT NULL AND finalized_by_id IS NOT NULL)),
    CONSTRAINT fk_quality_inspection_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_gate_entry_branch
        FOREIGN KEY (organization_id, branch_id, gate_entry_id)
        REFERENCES procurement.gate_entry (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_ticket_branch
        FOREIGN KEY (organization_id, branch_id, weighbridge_ticket_id)
        REFERENCES procurement.weighbridge_ticket (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_supplier_org
        FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_purchase_order_org
        FOREIGN KEY (organization_id, purchase_order_id)
        REFERENCES procurement.purchase_order (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_po_line_org
        FOREIGN KEY (organization_id, purchase_order_line_id)
        REFERENCES procurement.purchase_order_line (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_specification_org
        FOREIGN KEY (organization_id, specification_id)
        REFERENCES procurement.quality_specification (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_reinspects_org
        FOREIGN KEY (organization_id, reinspects_inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_superseded_by_org
        FOREIGN KEY (organization_id, superseded_by_inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_voided_by FOREIGN KEY (voided_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_inspection_finalized_by FOREIGN KEY (finalized_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_QUALITY_SAMPLE = """
CREATE TABLE procurement.quality_sample (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    inspection_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    collected_by_id UUID NOT NULL,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_quality_sample PRIMARY KEY (id),
    CONSTRAINT uq_quality_sample_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_sample_branch_id UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_quality_sample_inspection_sequence
        UNIQUE (inspection_id, sequence_no),
    CONSTRAINT ck_quality_sample_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT fk_quality_sample_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_sample_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_sample_inspection_branch
        FOREIGN KEY (organization_id, branch_id, inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_sample_collected_by FOREIGN KEY (collected_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INSPECTION_DESIGNATED_SAMPLE_FK = """
ALTER TABLE procurement.quality_inspection
    ADD CONSTRAINT fk_quality_inspection_designated_sample_branch
    FOREIGN KEY (organization_id, branch_id, designated_sample_id)
    REFERENCES procurement.quality_sample (organization_id, branch_id, id)
    ON DELETE RESTRICT
"""

_QUALITY_OBSERVATION = """
CREATE TABLE procurement.quality_observation (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    inspection_id UUID NOT NULL,
    sample_id UUID NOT NULL,
    parameter_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    observed_value NUMERIC(9,6) NOT NULL,
    measurement_method VARCHAR(64),
    is_active BOOLEAN NOT NULL DEFAULT true,
    supersedes_observation_id UUID,
    correction_reason TEXT,
    measured_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recorded_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_observation PRIMARY KEY (id),
    CONSTRAINT uq_quality_observation_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_observation_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_quality_observation_inspection_sequence
        UNIQUE (inspection_id, sequence_no),
    CONSTRAINT ck_quality_observation_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT ck_quality_observation_observed_allowed
        CHECK (observed_value >= 0 AND observed_value <= 100),
    CONSTRAINT ck_quality_observation_correction_reason_required
        CHECK (supersedes_observation_id IS NULL OR
               (correction_reason IS NOT NULL AND length(correction_reason) > 0)),
    CONSTRAINT fk_quality_observation_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_inspection_branch
        FOREIGN KEY (organization_id, branch_id, inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_sample_branch
        FOREIGN KEY (organization_id, branch_id, sample_id)
        REFERENCES procurement.quality_sample (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_parameter_org
        FOREIGN KEY (organization_id, parameter_id)
        REFERENCES procurement.quality_parameter (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_supersedes_org
        FOREIGN KEY (organization_id, supersedes_observation_id)
        REFERENCES procurement.quality_observation (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_observation_recorded_by FOREIGN KEY (recorded_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_QUALITY_EVALUATION = """
CREATE TABLE procurement.quality_evaluation (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    inspection_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    specification_id UUID NOT NULL,
    physical_net_load NUMERIC(18,12) NOT NULL,
    physical_net_load_unit_code VARCHAR(20) NOT NULL DEFAULT 'KG',
    total_deduction NUMERIC(18,12) NOT NULL,
    quality_adjusted_quantity NUMERIC(18,12) NOT NULL,
    recommendation VARCHAR(32) NOT NULL,
    mandatory_rejection BOOLEAN NOT NULL DEFAULT false,
    warnings JSONB NOT NULL,
    calculation_version VARCHAR(32) NOT NULL,
    inputs JSONB NOT NULL,
    specification_snapshot JSONB NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    calculated_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_evaluation PRIMARY KEY (id),
    CONSTRAINT uq_quality_evaluation_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_evaluation_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_quality_evaluation_inspection_sequence
        UNIQUE (inspection_id, sequence_no),
    CONSTRAINT ck_quality_evaluation_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT ck_quality_evaluation_net_load_positive
        CHECK (physical_net_load > 0),
    CONSTRAINT ck_quality_evaluation_net_load_unit_allowed
        CHECK (physical_net_load_unit_code = 'KG'),
    CONSTRAINT ck_quality_evaluation_deduction_non_negative
        CHECK (total_deduction >= 0),
    CONSTRAINT ck_quality_evaluation_adjusted_non_negative
        CHECK (quality_adjusted_quantity >= 0),
    CONSTRAINT ck_quality_evaluation_deduction_within_net_load
        CHECK (total_deduction <= physical_net_load),
    CONSTRAINT ck_quality_evaluation_adjusted_consistent
        CHECK (quality_adjusted_quantity =
               physical_net_load - total_deduction),
    CONSTRAINT ck_quality_evaluation_recommendation_allowed
        CHECK (recommendation IN ('accepted','conditionally_accepted',
                                  'rejected','requires_review')),
    CONSTRAINT ck_quality_evaluation_warnings_array
        CHECK (jsonb_typeof(warnings) = 'array'),
    CONSTRAINT ck_quality_evaluation_inputs_object
        CHECK (jsonb_typeof(inputs) = 'object'),
    CONSTRAINT ck_quality_evaluation_snapshot_object
        CHECK (jsonb_typeof(specification_snapshot) = 'object'),
    CONSTRAINT fk_quality_evaluation_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_inspection_branch
        FOREIGN KEY (organization_id, branch_id, inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_specification_org
        FOREIGN KEY (organization_id, specification_id)
        REFERENCES procurement.quality_specification (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_calculated_by FOREIGN KEY (calculated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INSPECTION_CURRENT_EVALUATION_FK = """
ALTER TABLE procurement.quality_inspection
    ADD CONSTRAINT fk_quality_inspection_current_evaluation_org
    FOREIGN KEY (organization_id, current_evaluation_id)
    REFERENCES procurement.quality_evaluation (organization_id, id)
    ON DELETE RESTRICT
"""

_QUALITY_EVALUATION_DEDUCTION = r"""
CREATE TABLE procurement.quality_evaluation_deduction (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    evaluation_id UUID NOT NULL,
    sequence_no INTEGER NOT NULL,
    rule_key VARCHAR(128) NOT NULL,
    policy_id UUID NOT NULL,
    policy_code VARCHAR(40) NOT NULL,
    policy_version INTEGER NOT NULL,
    policy_type VARCHAR(40) NOT NULL,
    parameter_id UUID,
    calculation_basis VARCHAR(32) NOT NULL,
    basis_quantity NUMERIC(18,12) NOT NULL,
    unrounded_amount TEXT NOT NULL,
    deduction_amount NUMERIC(18,12) NOT NULL,
    explanation TEXT NOT NULL,
    affects VARCHAR(24) NOT NULL,
    CONSTRAINT pk_quality_evaluation_deduction PRIMARY KEY (id),
    CONSTRAINT uq_quality_evaluation_deduction_org_id
        UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_evaluation_deduction_sequence
        UNIQUE (evaluation_id, sequence_no),
    CONSTRAINT uq_quality_evaluation_deduction_rule
        UNIQUE (evaluation_id, rule_key),
    CONSTRAINT ck_quality_evaluation_deduction_sequence_positive
        CHECK (sequence_no >= 1),
    CONSTRAINT ck_quality_evaluation_deduction_policy_version_positive
        CHECK (policy_version >= 1),
    CONSTRAINT ck_quality_evaluation_deduction_basis_non_negative
        CHECK (basis_quantity >= 0),
    CONSTRAINT ck_quality_evaluation_deduction_deduction_non_negative
        CHECK (deduction_amount >= 0),
    CONSTRAINT ck_quality_evaluation_deduction_unrounded_format
        CHECK (unrounded_amount ~ '^[0-9]+(\.[0-9]+)?$'),
    CONSTRAINT ck_quality_evaluation_deduction_affects_allowed
        CHECK (affects IN ('commercial_quantity','both')),
    CONSTRAINT fk_quality_evaluation_deduction_organization
        FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_deduction_evaluation_org
        FOREIGN KEY (organization_id, evaluation_id)
        REFERENCES procurement.quality_evaluation (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_deduction_policy_org
        FOREIGN KEY (organization_id, policy_id)
        REFERENCES procurement.deduction_policy (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_evaluation_deduction_parameter_org
        FOREIGN KEY (organization_id, parameter_id)
        REFERENCES procurement.quality_parameter (organization_id, id)
        ON DELETE RESTRICT
)
"""

_QUALITY_DECISION = """
CREATE TABLE procurement.quality_decision (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    inspection_id UUID NOT NULL,
    evaluation_id UUID NOT NULL,
    weighbridge_ticket_id UUID NOT NULL,
    outcome VARCHAR(32) NOT NULL,
    calculated_recommendation VARCHAR(32) NOT NULL,
    reason TEXT,
    is_override BOOLEAN NOT NULL DEFAULT false,
    override_reason TEXT,
    override_authorized_by_id UUID,
    override_authorized_at TIMESTAMPTZ,
    is_authoritative BOOLEAN NOT NULL DEFAULT true,
    superseded_at TIMESTAMPTZ,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_by_id UUID NOT NULL,
    CONSTRAINT pk_quality_decision PRIMARY KEY (id),
    CONSTRAINT uq_quality_decision_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_quality_decision_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_quality_decision_inspection UNIQUE (inspection_id),
    CONSTRAINT ck_quality_decision_outcome_allowed
        CHECK (outcome IN ('accepted','conditionally_accepted',
                           'rejected','requires_review')),
    CONSTRAINT ck_quality_decision_recommendation_allowed
        CHECK (calculated_recommendation IN ('accepted','conditionally_accepted',
                                             'rejected','requires_review')),
    CONSTRAINT ck_quality_decision_override_fields
        CHECK (NOT is_override OR
               (override_reason IS NOT NULL AND override_authorized_by_id IS NOT NULL
                AND override_authorized_at IS NOT NULL)),
    CONSTRAINT ck_quality_decision_superseded_fields
        CHECK (is_authoritative OR superseded_at IS NOT NULL),
    CONSTRAINT fk_quality_decision_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_inspection_branch
        FOREIGN KEY (organization_id, branch_id, inspection_id)
        REFERENCES procurement.quality_inspection (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_evaluation_org
        FOREIGN KEY (organization_id, evaluation_id)
        REFERENCES procurement.quality_evaluation (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_ticket_branch
        FOREIGN KEY (organization_id, branch_id, weighbridge_ticket_id)
        REFERENCES procurement.weighbridge_ticket (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_decided_by FOREIGN KEY (decided_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_quality_decision_override_by FOREIGN KEY (override_authorized_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """CREATE INDEX ix_quality_parameter_org_active
       ON procurement.quality_parameter (organization_id, is_active)""",
    """CREATE INDEX ix_deduction_policy_org_status
       ON procurement.deduction_policy (organization_id, status)""",
    """CREATE INDEX ix_deduction_policy_org_code
       ON procurement.deduction_policy (organization_id, code)""",
    """CREATE INDEX ix_deduction_policy_org_parameter
       ON procurement.deduction_policy (organization_id, parameter_id)""",
    """CREATE INDEX ix_deduction_policy_org_branch
       ON procurement.deduction_policy (organization_id, branch_id)""",
    """CREATE INDEX ix_quality_specification_org_status
       ON procurement.quality_specification (organization_id, status)""",
    """CREATE INDEX ix_quality_specification_org_code
       ON procurement.quality_specification (organization_id, code)""",
    """CREATE INDEX ix_quality_specification_org_branch
       ON procurement.quality_specification (organization_id, branch_id)""",
    """CREATE INDEX ix_quality_specification_org_contract
       ON procurement.quality_specification (organization_id, contract_id)""",
    """CREATE INDEX ix_quality_specification_org_product
       ON procurement.quality_specification (organization_id, product_id)""",
    """CREATE INDEX ix_quality_specification_org_effective
       ON procurement.quality_specification (organization_id, effective_from)""",
    """CREATE INDEX ix_quality_requirement_specification
       ON procurement.quality_specification_requirement
       (organization_id, specification_id)""",
    """CREATE INDEX ix_quality_requirement_parameter
       ON procurement.quality_specification_requirement
       (organization_id, parameter_id)""",
    """CREATE INDEX ix_quality_requirement_policy
       ON procurement.quality_specification_requirement
       (organization_id, deduction_policy_id)""",
    """CREATE INDEX ix_quality_inspection_org_status
       ON procurement.quality_inspection (organization_id, status)""",
    """CREATE INDEX ix_quality_inspection_org_branch_status
       ON procurement.quality_inspection (organization_id, branch_id, status)""",
    """CREATE INDEX ix_quality_inspection_ticket
       ON procurement.quality_inspection (organization_id, weighbridge_ticket_id)""",
    """CREATE INDEX ix_quality_inspection_gate_entry
       ON procurement.quality_inspection (organization_id, gate_entry_id)""",
    """CREATE INDEX ix_quality_inspection_supplier
       ON procurement.quality_inspection (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_quality_inspection_product
       ON procurement.quality_inspection (organization_id, product_id)""",
    """CREATE INDEX ix_quality_inspection_contract
       ON procurement.quality_inspection (organization_id, contract_id)""",
    """CREATE INDEX ix_quality_inspection_purchase_order
       ON procurement.quality_inspection (organization_id, purchase_order_id)""",
    """CREATE INDEX ix_quality_inspection_specification
       ON procurement.quality_inspection (organization_id, specification_id)""",
    """CREATE INDEX ix_quality_inspection_date
       ON procurement.quality_inspection (organization_id, inspection_date)""",
    """CREATE INDEX ix_quality_inspection_reinspects
       ON procurement.quality_inspection
       (organization_id, reinspects_inspection_id)""",
    """CREATE UNIQUE INDEX uq_quality_inspection_one_active_ticket
       ON procurement.quality_inspection (organization_id, weighbridge_ticket_id)
       WHERE status IN ('draft','sampling','ready_for_evaluation',
                        'evaluated','pending_review')""",
    """CREATE UNIQUE INDEX uq_quality_inspection_one_reinspection
       ON procurement.quality_inspection (organization_id, reinspects_inspection_id)
       WHERE reinspects_inspection_id IS NOT NULL AND status <> 'voided'""",
    """CREATE INDEX ix_quality_sample_inspection
       ON procurement.quality_sample (organization_id, inspection_id)""",
    """CREATE INDEX ix_quality_sample_org_branch_collected
       ON procurement.quality_sample (organization_id, branch_id, collected_at)""",
    """CREATE INDEX ix_quality_observation_inspection
       ON procurement.quality_observation (organization_id, inspection_id)""",
    """CREATE INDEX ix_quality_observation_sample
       ON procurement.quality_observation (organization_id, sample_id)""",
    """CREATE INDEX ix_quality_observation_parameter
       ON procurement.quality_observation (organization_id, parameter_id)""",
    """CREATE UNIQUE INDEX uq_quality_observation_active_sample_parameter
       ON procurement.quality_observation (sample_id, parameter_id)
       WHERE is_active""",
    """CREATE INDEX ix_quality_evaluation_inspection
       ON procurement.quality_evaluation (organization_id, inspection_id)""",
    """CREATE INDEX ix_quality_evaluation_org_branch_calculated
       ON procurement.quality_evaluation
       (organization_id, branch_id, calculated_at)""",
    """CREATE INDEX ix_quality_evaluation_specification
       ON procurement.quality_evaluation (organization_id, specification_id)""",
    """CREATE INDEX ix_quality_evaluation_deduction_evaluation
       ON procurement.quality_evaluation_deduction
       (organization_id, evaluation_id)""",
    """CREATE INDEX ix_quality_evaluation_deduction_policy
       ON procurement.quality_evaluation_deduction (organization_id, policy_id)""",
    """CREATE INDEX ix_quality_decision_org_outcome
       ON procurement.quality_decision (organization_id, outcome)""",
    """CREATE INDEX ix_quality_decision_ticket
       ON procurement.quality_decision
       (organization_id, weighbridge_ticket_id)""",
    """CREATE INDEX ix_quality_decision_inspection
       ON procurement.quality_decision (organization_id, inspection_id)""",
    """CREATE INDEX ix_quality_decision_org_decided
       ON procurement.quality_decision (organization_id, decided_at)""",
    """CREATE UNIQUE INDEX uq_quality_decision_authoritative_ticket
       ON procurement.quality_decision (organization_id, weighbridge_ticket_id)
       WHERE is_authoritative""",
)

PERMISSION_INSERT = """
INSERT INTO iam.permission (id, code, module, description)
VALUES (:id, :code, :module, :description)
ON CONFLICT (code) DO NOTHING
"""

# Frozen RFC 9562 v7-shaped constants. Descriptions MUST match
# procurement/application/permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000006d1",
        "procurement:quality_specifications.read",
        "List and view quality specifications, deduction policies, and parameter definitions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d2",
        "procurement:quality_specifications.manage",
        "Create/update draft specifications, policies, and parameter definitions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d3",
        "procurement:quality_specifications.approve",
        "Approve, activate, and retire quality specifications and deduction policies.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d4",
        "procurement:quality_inspections.read",
        "List/view inspections, samples, observations, evaluations, and decisions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d5",
        "procurement:quality_inspections.create",
        "Create quality inspections for eligible finalized weighbridge tickets.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d6",
        "procurement:quality_inspections.record",
        "Record and correct quality samples and observations.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d7",
        "procurement:quality_inspections.evaluate",
        "Evaluate quality inspections and submit them for review.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d8",
        "procurement:quality_inspections.finalize",
        "Finalize quality decisions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006d9",
        "procurement:quality_inspections.override",
        "Authorize manual overrides and conditional acceptance.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006da",
        "procurement:quality_inspections.reinspect",
        "Request reinspection of an existing quality inspection.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006db",
        "procurement:quality_inspections.void",
        "Void quality inspections with a reason.",
    ),
    (
        "01936f00-0000-7000-8000-0000000006dc",
        "procurement:quality_operations.read",
        "View bounded quality operational queries.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS procurement"))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_DROP))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_ADD))
    op.execute(sa.text(_QUALITY_PARAMETER))
    op.execute(sa.text(_DEDUCTION_POLICY))
    op.execute(sa.text(_QUALITY_SPECIFICATION))
    op.execute(sa.text(_QUALITY_REQUIREMENT))
    op.execute(sa.text(_QUALITY_INSPECTION))
    op.execute(sa.text(_QUALITY_SAMPLE))
    op.execute(sa.text(_INSPECTION_DESIGNATED_SAMPLE_FK))
    op.execute(sa.text(_QUALITY_OBSERVATION))
    op.execute(sa.text(_QUALITY_EVALUATION))
    op.execute(sa.text(_INSPECTION_CURRENT_EVALUATION_FK))
    op.execute(sa.text(_QUALITY_EVALUATION_DEDUCTION))
    op.execute(sa.text(_QUALITY_DECISION))
    for statement in _INDEXES:
        op.execute(sa.text(statement))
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


DESIGNATED_SAMPLE_FK_DROP = """
ALTER TABLE procurement.quality_inspection
    DROP CONSTRAINT fk_quality_inspection_designated_sample_branch
"""

CURRENT_EVALUATION_FK_DROP = """
ALTER TABLE procurement.quality_inspection
    DROP CONSTRAINT fk_quality_inspection_current_evaluation_org
"""

DOCUMENT_SEQUENCE_DROP_0038 = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

DOCUMENT_SEQUENCE_RESTORE = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN
           ('contract','purchase_order','gate_entry','weighbridge_ticket'))
"""


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(sa.text("DROP TABLE procurement.quality_decision"))
    op.execute(sa.text("DROP TABLE procurement.quality_evaluation_deduction"))
    op.execute(sa.text(CURRENT_EVALUATION_FK_DROP))
    op.execute(sa.text("DROP TABLE procurement.quality_evaluation"))
    op.execute(sa.text("DROP TABLE procurement.quality_observation"))
    op.execute(sa.text(DESIGNATED_SAMPLE_FK_DROP))
    op.execute(sa.text("DROP TABLE procurement.quality_sample"))
    op.execute(sa.text("DROP TABLE procurement.quality_inspection"))
    op.execute(sa.text("DROP TABLE procurement.quality_specification_requirement"))
    op.execute(sa.text("DROP TABLE procurement.quality_specification"))
    op.execute(sa.text("DROP TABLE procurement.deduction_policy"))
    op.execute(sa.text("DROP TABLE procurement.quality_parameter"))
    op.execute(sa.text(DOCUMENT_SEQUENCE_DROP_0038))
    op.execute(sa.text(DOCUMENT_SEQUENCE_RESTORE))
