"""P3.2 weighbridge measurement and finalized ticket immutability guards.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-27

Makes weighment_event rows append-only except the controlled active -> inactive
deactivation performed by reweigh and ticket void, and protects finalized
weighbridge_ticket measurements/metadata from runtime-role mutation.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVENT_GUARD = """
CREATE OR REPLACE FUNCTION procurement.weighment_event_immutable_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.weighment_event_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.ticket_id IS DISTINCT FROM OLD.ticket_id
       OR NEW.gate_entry_id IS DISTINCT FROM OLD.gate_entry_id
       OR NEW.station_id IS DISTINCT FROM OLD.station_id
       OR NEW.measurement_role IS DISTINCT FROM OLD.measurement_role
       OR NEW.sequence_no IS DISTINCT FROM OLD.sequence_no
       OR NEW.weight_value IS DISTINCT FROM OLD.weight_value
       OR NEW.unit_id IS DISTINCT FROM OLD.unit_id
       OR NEW.unit_code_snapshot IS DISTINCT FROM OLD.unit_code_snapshot
       OR NEW.unit_factor_snapshot IS DISTINCT FROM OLD.unit_factor_snapshot
       OR NEW.dimension_code IS DISTINCT FROM OLD.dimension_code
       OR NEW.canonical_weight IS DISTINCT FROM OLD.canonical_weight
       OR NEW.entry_source IS DISTINCT FROM OLD.entry_source
       OR NEW.supersedes_event_id IS DISTINCT FROM OLD.supersedes_event_id
       OR NEW.reweigh_reason IS DISTINCT FROM OLD.reweigh_reason
       OR NEW.measured_at IS DISTINCT FROM OLD.measured_at
       OR NEW.recorded_at IS DISTINCT FROM OLD.recorded_at
       OR NEW.recorded_by_id IS DISTINCT FROM OLD.recorded_by_id THEN
        RAISE EXCEPTION 'procurement.weighment_event_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.is_active IS DISTINCT FROM OLD.is_active
       AND NOT (OLD.is_active AND NOT NEW.is_active) THEN
        RAISE EXCEPTION 'procurement.weighment_event_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_TICKET_GUARD = """
CREATE OR REPLACE FUNCTION procurement.weighbridge_ticket_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'procurement.weighbridge_ticket_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.branch_id IS DISTINCT FROM OLD.branch_id
       OR NEW.gate_entry_id IS DISTINCT FROM OLD.gate_entry_id
       OR NEW.ticket_number IS DISTINCT FROM OLD.ticket_number
       OR NEW.station_id IS DISTINCT FROM OLD.station_id
       OR NEW.replaces_ticket_id IS DISTINCT FROM OLD.replaces_ticket_id
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id THEN
        RAISE EXCEPTION 'procurement.weighbridge_ticket_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF OLD.status = 'voided' THEN
        RAISE EXCEPTION 'procurement.weighbridge_ticket_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (
            (OLD.status = 'open'
             AND NEW.status IN ('first_weighment_recorded', 'voided'))
            OR (OLD.status = 'first_weighment_recorded'
                AND NEW.status IN ('ready_for_finalization', 'voided'))
            OR (OLD.status = 'ready_for_finalization'
                AND NEW.status IN ('finalized', 'voided'))
            OR (OLD.status = 'finalized' AND NEW.status = 'voided')
        ) THEN
            RAISE EXCEPTION 'procurement.weighbridge_ticket_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    IF (OLD.loaded_weighment_event_id IS NOT NULL
            AND NEW.loaded_weighment_event_id
                IS DISTINCT FROM OLD.loaded_weighment_event_id)
       OR (OLD.empty_weighment_event_id IS NOT NULL
           AND NEW.empty_weighment_event_id
               IS DISTINCT FROM OLD.empty_weighment_event_id)
       OR (OLD.loaded_weight_canonical IS NOT NULL
           AND NEW.loaded_weight_canonical IS DISTINCT FROM OLD.loaded_weight_canonical)
       OR (OLD.empty_weight_canonical IS NOT NULL
           AND NEW.empty_weight_canonical IS DISTINCT FROM OLD.empty_weight_canonical)
       OR (OLD.net_load_weight IS NOT NULL
           AND NEW.net_load_weight IS DISTINCT FROM OLD.net_load_weight)
       OR (OLD.net_load_unit_code IS NOT NULL
           AND NEW.net_load_unit_code IS DISTINCT FROM OLD.net_load_unit_code)
       OR (OLD.finalized_at IS NOT NULL
           AND NEW.finalized_at IS DISTINCT FROM OLD.finalized_at)
       OR (OLD.finalized_by_id IS NOT NULL
           AND NEW.finalized_by_id IS DISTINCT FROM OLD.finalized_by_id) THEN
        RAISE EXCEPTION 'procurement.weighbridge_ticket_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF (
        NEW.loaded_weighment_event_id IS DISTINCT FROM OLD.loaded_weighment_event_id
        OR NEW.empty_weighment_event_id IS DISTINCT FROM OLD.empty_weighment_event_id
        OR NEW.loaded_weight_canonical IS DISTINCT FROM OLD.loaded_weight_canonical
        OR NEW.empty_weight_canonical IS DISTINCT FROM OLD.empty_weight_canonical
        OR NEW.net_load_weight IS DISTINCT FROM OLD.net_load_weight
        OR NEW.net_load_unit_code IS DISTINCT FROM OLD.net_load_unit_code
        OR NEW.finalized_at IS DISTINCT FROM OLD.finalized_at
        OR NEW.finalized_by_id IS DISTINCT FROM OLD.finalized_by_id
    ) AND NOT (
        OLD.status = 'ready_for_finalization' AND NEW.status = 'finalized'
    ) THEN
        RAISE EXCEPTION 'procurement.weighbridge_ticket_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

_TRIGGERS = """
CREATE TRIGGER trg_weighment_event_immutable
BEFORE UPDATE OR DELETE ON procurement.weighment_event
FOR EACH ROW EXECUTE FUNCTION procurement.weighment_event_immutable_guard();

CREATE TRIGGER trg_weighbridge_ticket_guard
BEFORE UPDATE OR DELETE ON procurement.weighbridge_ticket
FOR EACH ROW EXECUTE FUNCTION procurement.weighbridge_ticket_guard();
"""

_DROP = """
DROP TRIGGER IF EXISTS trg_weighbridge_ticket_guard
    ON procurement.weighbridge_ticket;
DROP TRIGGER IF EXISTS trg_weighment_event_immutable
    ON procurement.weighment_event;
DROP FUNCTION IF EXISTS procurement.weighbridge_ticket_guard();
DROP FUNCTION IF EXISTS procurement.weighment_event_immutable_guard();
"""


def upgrade() -> None:
    op.execute(sa.text(_EVENT_GUARD))
    op.execute(sa.text(_TICKET_GUARD))
    op.execute(sa.text(_TRIGGERS))


def downgrade() -> None:
    op.execute(sa.text(_DROP))
