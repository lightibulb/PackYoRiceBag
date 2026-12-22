"""quality designation reason and database immutability guards (P3.3)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-22

Adds the designated-sample selection reason to quality_inspection and enforces
historical evidence integrity at the database boundary:

- specifications and deduction policies are immutable once approved/active/
  retired (status transitions stay restricted to the documented lifecycle);
- requirements can only be inserted/updated/deleted while their parent
  specification is a draft;
- parameter definition core fields are immutable;
- observations and decisions allow only their documented deactivation/supersession
  updates; samples/evaluations/deduction lines are append-only.

No existing rows or calculations are rewritten.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADD_DESIGNATED_REASON = """
ALTER TABLE procurement.quality_inspection
    ADD COLUMN designated_sample_reason TEXT
"""

_GUARD_FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION procurement.quality_specification_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.quality_specification_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'retired' THEN
        RAISE EXCEPTION 'procurement.quality_specification_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.code IS DISTINCT FROM OLD.code
       OR NEW.spec_version IS DISTINCT FROM OLD.spec_version THEN
        RAISE EXCEPTION 'procurement.quality_specification_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'draft' THEN
        IF NEW.status IS DISTINCT FROM OLD.status
           AND NEW.status NOT IN ('approved','retired') THEN
            RAISE EXCEPTION 'procurement.quality_specification_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.description IS DISTINCT FROM OLD.description
       OR NEW.contract_id IS DISTINCT FROM OLD.contract_id
       OR NEW.product_id IS DISTINCT FROM OLD.product_id
       OR NEW.packaging_policy_id IS DISTINCT FROM OLD.packaging_policy_id
       OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
       OR NEW.effective_to IS DISTINCT FROM OLD.effective_to THEN
        RAISE EXCEPTION 'procurement.quality_specification_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (
            (OLD.status = 'approved' AND NEW.status IN ('active','retired'))
            OR (OLD.status = 'active' AND NEW.status = 'retired')
        ) THEN
            RAISE EXCEPTION 'procurement.quality_specification_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION procurement.deduction_policy_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.deduction_policy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'retired' THEN
        RAISE EXCEPTION 'procurement.deduction_policy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.code IS DISTINCT FROM OLD.code
       OR NEW.policy_version IS DISTINCT FROM OLD.policy_version THEN
        RAISE EXCEPTION 'procurement.deduction_policy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'draft' THEN
        IF NEW.status IS DISTINCT FROM OLD.status
           AND NEW.status NOT IN ('approved','retired') THEN
            RAISE EXCEPTION 'procurement.deduction_policy_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.description IS DISTINCT FROM OLD.description
       OR NEW.policy_type IS DISTINCT FROM OLD.policy_type
       OR NEW.parameter_id IS DISTINCT FROM OLD.parameter_id
       OR NEW.reference_value IS DISTINCT FROM OLD.reference_value
       OR NEW.calculation_basis IS DISTINCT FROM OLD.calculation_basis
       OR NEW.fixed_mass_kg IS DISTINCT FROM OLD.fixed_mass_kg
       OR NEW.tare_per_package_kg IS DISTINCT FROM OLD.tare_per_package_kg
       OR NEW.rounding_scale IS DISTINCT FROM OLD.rounding_scale
       OR NEW.rounding_mode IS DISTINCT FROM OLD.rounding_mode
       OR NEW.affects IS DISTINCT FROM OLD.affects
       OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
       OR NEW.effective_to IS DISTINCT FROM OLD.effective_to THEN
        RAISE EXCEPTION 'procurement.deduction_policy_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (
            (OLD.status = 'approved' AND NEW.status IN ('active','retired'))
            OR (OLD.status = 'active' AND NEW.status = 'retired')
        ) THEN
            RAISE EXCEPTION 'procurement.deduction_policy_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_requirement_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    parent_status TEXT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        SELECT status INTO parent_status
          FROM procurement.quality_specification
         WHERE organization_id = OLD.organization_id
           AND id = OLD.specification_id;
        IF parent_status IS DISTINCT FROM 'draft' THEN
            RAISE EXCEPTION 'procurement.quality_requirement_immutable'
                USING ERRCODE = '23514';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.specification_id IS DISTINCT FROM OLD.specification_id THEN
            RAISE EXCEPTION 'procurement.quality_requirement_immutable'
                USING ERRCODE = '23514';
        END IF;
        SELECT status INTO parent_status
          FROM procurement.quality_specification
         WHERE organization_id = OLD.organization_id
           AND id = OLD.specification_id;
    ELSE
        SELECT status INTO parent_status
          FROM procurement.quality_specification
         WHERE organization_id = NEW.organization_id
           AND id = NEW.specification_id;
    END IF;
    IF parent_status IS DISTINCT FROM 'draft' THEN
        RAISE EXCEPTION 'procurement.quality_requirement_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_parameter_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.quality_parameter_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.code IS DISTINCT FROM OLD.code
       OR NEW.value_kind IS DISTINCT FROM OLD.value_kind
       OR NEW.min_value IS DISTINCT FROM OLD.min_value
       OR NEW.max_value IS DISTINCT FROM OLD.max_value
       OR NEW.decimal_places IS DISTINCT FROM OLD.decimal_places
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id THEN
        RAISE EXCEPTION 'procurement.quality_parameter_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_sample_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'procurement.quality_sample_immutable'
        USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_observation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.quality_observation_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.is_active IS TRUE
       AND NEW.is_active IS FALSE
       AND NEW.organization_id IS NOT DISTINCT FROM OLD.organization_id
       AND NEW.id IS NOT DISTINCT FROM OLD.id
       AND NEW.branch_id IS NOT DISTINCT FROM OLD.branch_id
       AND NEW.inspection_id IS NOT DISTINCT FROM OLD.inspection_id
       AND NEW.sample_id IS NOT DISTINCT FROM OLD.sample_id
       AND NEW.parameter_id IS NOT DISTINCT FROM OLD.parameter_id
       AND NEW.sequence_no IS NOT DISTINCT FROM OLD.sequence_no
       AND NEW.observed_value IS NOT DISTINCT FROM OLD.observed_value
       AND NEW.measurement_method IS NOT DISTINCT FROM OLD.measurement_method
       AND NEW.supersedes_observation_id IS NOT DISTINCT FROM OLD.supersedes_observation_id
       AND NEW.correction_reason IS NOT DISTINCT FROM OLD.correction_reason
       AND NEW.measured_at IS NOT DISTINCT FROM OLD.measured_at
       AND NEW.recorded_at IS NOT DISTINCT FROM OLD.recorded_at
       AND NEW.recorded_by_id IS NOT DISTINCT FROM OLD.recorded_by_id THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'procurement.quality_observation_immutable'
        USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_evaluation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'procurement.quality_evaluation_immutable'
        USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_evaluation_deduction_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'procurement.quality_evaluation_deduction_immutable'
        USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION procurement.quality_decision_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.quality_decision_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.is_authoritative IS TRUE
       AND NEW.is_authoritative IS FALSE
       AND NEW.superseded_at IS NOT NULL
       AND NEW.organization_id IS NOT DISTINCT FROM OLD.organization_id
       AND NEW.id IS NOT DISTINCT FROM OLD.id
       AND NEW.branch_id IS NOT DISTINCT FROM OLD.branch_id
       AND NEW.inspection_id IS NOT DISTINCT FROM OLD.inspection_id
       AND NEW.evaluation_id IS NOT DISTINCT FROM OLD.evaluation_id
       AND NEW.weighbridge_ticket_id IS NOT DISTINCT FROM OLD.weighbridge_ticket_id
       AND NEW.outcome IS NOT DISTINCT FROM OLD.outcome
       AND NEW.calculated_recommendation IS NOT DISTINCT FROM OLD.calculated_recommendation
       AND NEW.reason IS NOT DISTINCT FROM OLD.reason
       AND NEW.is_override IS NOT DISTINCT FROM OLD.is_override
       AND NEW.override_reason IS NOT DISTINCT FROM OLD.override_reason
       AND NEW.override_authorized_by_id IS NOT DISTINCT FROM OLD.override_authorized_by_id
       AND NEW.override_authorized_at IS NOT DISTINCT FROM OLD.override_authorized_at
       AND NEW.decided_at IS NOT DISTINCT FROM OLD.decided_at
       AND NEW.decided_by_id IS NOT DISTINCT FROM OLD.decided_by_id THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'procurement.quality_decision_immutable'
        USING ERRCODE = '23514';
END;
$$;
"""

_GUARD_TRIGGERS = """
CREATE TRIGGER trg_quality_specification_guard
BEFORE UPDATE OR DELETE ON procurement.quality_specification
FOR EACH ROW EXECUTE FUNCTION procurement.quality_specification_guard();

CREATE TRIGGER trg_deduction_policy_guard
BEFORE UPDATE OR DELETE ON procurement.deduction_policy
FOR EACH ROW EXECUTE FUNCTION procurement.deduction_policy_guard();

CREATE TRIGGER trg_quality_requirement_guard
BEFORE INSERT OR UPDATE OR DELETE ON procurement.quality_specification_requirement
FOR EACH ROW EXECUTE FUNCTION procurement.quality_requirement_guard();

CREATE TRIGGER trg_quality_parameter_guard
BEFORE UPDATE OR DELETE ON procurement.quality_parameter
FOR EACH ROW EXECUTE FUNCTION procurement.quality_parameter_guard();

CREATE TRIGGER trg_quality_sample_guard
BEFORE UPDATE OR DELETE ON procurement.quality_sample
FOR EACH ROW EXECUTE FUNCTION procurement.quality_sample_guard();

CREATE TRIGGER trg_quality_observation_guard
BEFORE UPDATE OR DELETE ON procurement.quality_observation
FOR EACH ROW EXECUTE FUNCTION procurement.quality_observation_guard();

CREATE TRIGGER trg_quality_evaluation_guard
BEFORE UPDATE OR DELETE ON procurement.quality_evaluation
FOR EACH ROW EXECUTE FUNCTION procurement.quality_evaluation_guard();

CREATE TRIGGER trg_quality_evaluation_deduction_guard
BEFORE UPDATE OR DELETE ON procurement.quality_evaluation_deduction
FOR EACH ROW EXECUTE FUNCTION procurement.quality_evaluation_deduction_guard();

CREATE TRIGGER trg_quality_decision_guard
BEFORE UPDATE OR DELETE ON procurement.quality_decision
FOR EACH ROW EXECUTE FUNCTION procurement.quality_decision_guard();
"""

_DROP_TRIGGERS = """
DROP TRIGGER IF EXISTS trg_quality_specification_guard
    ON procurement.quality_specification;
DROP TRIGGER IF EXISTS trg_deduction_policy_guard
    ON procurement.deduction_policy;
DROP TRIGGER IF EXISTS trg_quality_requirement_guard
    ON procurement.quality_specification_requirement;
DROP TRIGGER IF EXISTS trg_quality_parameter_guard
    ON procurement.quality_parameter;
DROP TRIGGER IF EXISTS trg_quality_sample_guard
    ON procurement.quality_sample;
DROP TRIGGER IF EXISTS trg_quality_observation_guard
    ON procurement.quality_observation;
DROP TRIGGER IF EXISTS trg_quality_evaluation_guard
    ON procurement.quality_evaluation;
DROP TRIGGER IF EXISTS trg_quality_evaluation_deduction_guard
    ON procurement.quality_evaluation_deduction;
DROP TRIGGER IF EXISTS trg_quality_decision_guard
    ON procurement.quality_decision;
"""

_DROP_FUNCTIONS = """
DROP FUNCTION IF EXISTS procurement.quality_specification_guard();
DROP FUNCTION IF EXISTS procurement.deduction_policy_guard();
DROP FUNCTION IF EXISTS procurement.quality_requirement_guard();
DROP FUNCTION IF EXISTS procurement.quality_parameter_guard();
DROP FUNCTION IF EXISTS procurement.quality_sample_guard();
DROP FUNCTION IF EXISTS procurement.quality_observation_guard();
DROP FUNCTION IF EXISTS procurement.quality_evaluation_guard();
DROP FUNCTION IF EXISTS procurement.quality_evaluation_deduction_guard();
DROP FUNCTION IF EXISTS procurement.quality_decision_guard();
"""

_DROP_COLUMN = """
ALTER TABLE procurement.quality_inspection
    DROP COLUMN designated_sample_reason
"""


def upgrade() -> None:
    op.execute(sa.text(_ADD_DESIGNATED_REASON))
    op.execute(sa.text(_GUARD_FUNCTIONS))
    op.execute(sa.text(_GUARD_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP_TRIGGERS))
    op.execute(sa.text(_DROP_FUNCTIONS))
    op.execute(sa.text(_DROP_COLUMN))
