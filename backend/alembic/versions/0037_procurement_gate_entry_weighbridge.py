"""gate entries, weighbridge stations, tickets, and weighment events (P3.2)

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-22

Creates procurement.weighbridge_station, procurement.gate_entry,
procurement.weighbridge_ticket, and procurement.weighment_event, and extends
procurement.document_sequence for gate_entry/weighbridge_ticket numbering.

No receipts, quality inspection, deductions, inventory movements, or accounting
postings are created here. All SQL is assigned literals with lines <= 100 chars.
Permission seeds are frozen literals (no runtime imports, no ids generator) and
grant nothing to roles; org_admin receives them through the non-platform prefix.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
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
           ('contract','purchase_order','gate_entry','weighbridge_ticket'))
"""

_STATION = """
CREATE TABLE procurement.weighbridge_station (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    code VARCHAR(32) NOT NULL,
    name VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_weighbridge_station PRIMARY KEY (id),
    CONSTRAINT uq_weighbridge_station_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_weighbridge_station_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_weighbridge_station_org_code UNIQUE (organization_id, code),
    CONSTRAINT ck_weighbridge_station_code_not_empty CHECK (length(code) > 0),
    CONSTRAINT ck_weighbridge_station_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT fk_weighbridge_station_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_station_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_station_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_station_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_GATE_ENTRY = """
CREATE TABLE procurement.gate_entry (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    gate_entry_number VARCHAR(64) NOT NULL,
    vehicle_registration_display VARCHAR(32) NOT NULL,
    vehicle_registration_normalized VARCHAR(24) NOT NULL,
    vehicle_type VARCHAR(32),
    trailer_registration VARCHAR(32),
    trailer_registration_normalized VARCHAR(24),
    transporter_party_id UUID,
    supplier_party_id UUID,
    contract_id UUID,
    purchase_order_id UUID,
    purchase_order_line_id UUID,
    expected_product_id UUID,
    expected_product_variant_id UUID,
    entry_purpose VARCHAR(64),
    remarks TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'registered',
    arrival_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    departure_at TIMESTAMPTZ,
    departed_by_id UUID,
    cancelled_at TIMESTAMPTZ,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_gate_entry PRIMARY KEY (id),
    CONSTRAINT uq_gate_entry_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_gate_entry_branch_id UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_gate_entry_org_number UNIQUE (organization_id, gate_entry_number),
    CONSTRAINT ck_gate_entry_status_allowed
        CHECK (status IN
               ('registered','weighing','weighment_completed','departed','cancelled')),
    CONSTRAINT ck_gate_entry_vehicle_display
        CHECK (length(vehicle_registration_display) > 0),
    CONSTRAINT ck_gate_entry_vehicle_norm
        CHECK (length(vehicle_registration_normalized) > 0),
    CONSTRAINT ck_gate_entry_trailer_pair
        CHECK ((trailer_registration IS NULL) =
               (trailer_registration_normalized IS NULL)),
    CONSTRAINT ck_gate_entry_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_gate_entry_departure_fields
        CHECK (status <> 'departed' OR
               (departure_at IS NOT NULL AND departed_by_id IS NOT NULL)),
    CONSTRAINT ck_gate_entry_cancel_fields
        CHECK (status <> 'cancelled' OR
               (cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL
                AND cancel_reason IS NOT NULL)),
    CONSTRAINT fk_gate_entry_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_branch_org FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_transporter_org
        FOREIGN KEY (organization_id, transporter_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_supplier_org
        FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_purchase_order_org
        FOREIGN KEY (organization_id, purchase_order_id)
        REFERENCES procurement.purchase_order (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_po_line_org
        FOREIGN KEY (organization_id, purchase_order_line_id)
        REFERENCES procurement.purchase_order_line (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_product_org
        FOREIGN KEY (organization_id, expected_product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_variant_org
        FOREIGN KEY (organization_id, expected_product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_departed_by FOREIGN KEY (departed_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_gate_entry_cancelled_by FOREIGN KEY (cancelled_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_TICKET = """
CREATE TABLE procurement.weighbridge_ticket (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    gate_entry_id UUID NOT NULL,
    ticket_number VARCHAR(64) NOT NULL,
    station_id UUID NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    replaces_ticket_id UUID,
    loaded_weighment_event_id UUID,
    empty_weighment_event_id UUID,
    loaded_weight_canonical NUMERIC(18,12),
    empty_weight_canonical NUMERIC(18,12),
    net_load_weight NUMERIC(18,12),
    net_load_unit_code VARCHAR(20),
    finalized_at TIMESTAMPTZ,
    finalized_by_id UUID,
    voided_at TIMESTAMPTZ,
    voided_by_id UUID,
    void_reason TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_weighbridge_ticket PRIMARY KEY (id),
    CONSTRAINT uq_weighbridge_ticket_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_weighbridge_ticket_branch_id
        UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_weighbridge_ticket_org_number
        UNIQUE (organization_id, ticket_number),
    CONSTRAINT ck_weighbridge_ticket_status_allowed
        CHECK (status IN ('open','first_weighment_recorded',
                          'ready_for_finalization','finalized','voided')),
    CONSTRAINT ck_weighbridge_ticket_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_weighbridge_ticket_loaded_positive
        CHECK (loaded_weight_canonical IS NULL OR loaded_weight_canonical > 0),
    CONSTRAINT ck_weighbridge_ticket_empty_positive
        CHECK (empty_weight_canonical IS NULL OR empty_weight_canonical > 0),
    CONSTRAINT ck_weighbridge_ticket_net_positive
        CHECK (net_load_weight IS NULL OR net_load_weight > 0),
    CONSTRAINT ck_weighbridge_ticket_result_pair
        CHECK ((loaded_weighment_event_id IS NULL) =
               (loaded_weight_canonical IS NULL)
               AND (empty_weighment_event_id IS NULL) =
               (empty_weight_canonical IS NULL)
               AND (loaded_weight_canonical IS NULL) =
               (empty_weight_canonical IS NULL)
               AND (net_load_weight IS NULL) =
               (loaded_weight_canonical IS NULL)),
    CONSTRAINT ck_weighbridge_ticket_result_consistent
        CHECK (loaded_weight_canonical IS NULL OR
               (loaded_weight_canonical > empty_weight_canonical
                AND net_load_weight =
                    loaded_weight_canonical - empty_weight_canonical)),
    CONSTRAINT ck_weighbridge_ticket_finalized_fields
        CHECK (status <> 'finalized' OR
               (finalized_at IS NOT NULL AND finalized_by_id IS NOT NULL
                AND loaded_weighment_event_id IS NOT NULL
                AND empty_weighment_event_id IS NOT NULL
                AND net_load_unit_code IS NOT NULL)),
    CONSTRAINT ck_weighbridge_ticket_void_fields
        CHECK (status <> 'voided' OR
               (voided_at IS NOT NULL AND voided_by_id IS NOT NULL
                AND void_reason IS NOT NULL)),
    CONSTRAINT ck_weighbridge_ticket_void_only_when_voided
        CHECK (status = 'voided' OR
               (voided_at IS NULL AND voided_by_id IS NULL AND void_reason IS NULL)),
    CONSTRAINT fk_weighbridge_ticket_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_gate_entry_branch
        FOREIGN KEY (organization_id, branch_id, gate_entry_id)
        REFERENCES procurement.gate_entry (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_station_branch
        FOREIGN KEY (organization_id, branch_id, station_id)
        REFERENCES procurement.weighbridge_station (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_replaces_branch
        FOREIGN KEY (organization_id, branch_id, replaces_ticket_id)
        REFERENCES procurement.weighbridge_ticket (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_finalized_by FOREIGN KEY (finalized_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighbridge_ticket_voided_by FOREIGN KEY (voided_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_WEIGHMENT_EVENT = """
CREATE TABLE procurement.weighment_event (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    ticket_id UUID NOT NULL,
    gate_entry_id UUID NOT NULL,
    station_id UUID NOT NULL,
    measurement_role VARCHAR(16) NOT NULL,
    sequence_no INTEGER NOT NULL,
    weight_value NUMERIC(18,3) NOT NULL,
    unit_id UUID NOT NULL,
    unit_code_snapshot VARCHAR(20) NOT NULL,
    unit_factor_snapshot NUMERIC(24,12) NOT NULL,
    dimension_code VARCHAR(20) NOT NULL,
    canonical_weight NUMERIC(18,12) NOT NULL,
    entry_source VARCHAR(16) NOT NULL DEFAULT 'manual',
    is_active BOOLEAN NOT NULL DEFAULT true,
    supersedes_event_id UUID,
    reweigh_reason TEXT,
    measured_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recorded_by_id UUID NOT NULL,
    CONSTRAINT pk_weighment_event PRIMARY KEY (id),
    CONSTRAINT uq_weighment_event_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_weighment_event_branch_id UNIQUE (organization_id, branch_id, id),
    CONSTRAINT uq_weighment_event_ticket_sequence UNIQUE (ticket_id, sequence_no),
    CONSTRAINT ck_weighment_event_role_allowed
        CHECK (measurement_role IN ('loaded','empty')),
    CONSTRAINT ck_weighment_event_source_allowed
        CHECK (entry_source IN ('manual')),
    CONSTRAINT ck_weighment_event_sequence_positive CHECK (sequence_no >= 1),
    CONSTRAINT ck_weighment_event_weight_positive CHECK (weight_value > 0),
    CONSTRAINT ck_weighment_event_canonical_positive CHECK (canonical_weight > 0),
    CONSTRAINT ck_weighment_event_factor_positive CHECK (unit_factor_snapshot > 0),
    CONSTRAINT ck_weighment_event_dimension_mass CHECK (dimension_code = 'mass'),
    CONSTRAINT ck_weighment_event_reweigh_reason_required
        CHECK (supersedes_event_id IS NULL OR
               (reweigh_reason IS NOT NULL AND length(reweigh_reason) > 0)),
    CONSTRAINT fk_weighment_event_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_branch_org
        FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_ticket_branch
        FOREIGN KEY (organization_id, branch_id, ticket_id)
        REFERENCES procurement.weighbridge_ticket (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_gate_entry_branch
        FOREIGN KEY (organization_id, branch_id, gate_entry_id)
        REFERENCES procurement.gate_entry (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_station_branch
        FOREIGN KEY (organization_id, branch_id, station_id)
        REFERENCES procurement.weighbridge_station (organization_id, branch_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_unit_org
        FOREIGN KEY (organization_id, unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_supersedes_org
        FOREIGN KEY (organization_id, supersedes_event_id)
        REFERENCES procurement.weighment_event (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_weighment_event_recorded_by FOREIGN KEY (recorded_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_TICKET_LOADED_EVENT_FK = """
ALTER TABLE procurement.weighbridge_ticket
    ADD CONSTRAINT fk_weighbridge_ticket_loaded_event_org
    FOREIGN KEY (organization_id, loaded_weighment_event_id)
    REFERENCES procurement.weighment_event (organization_id, id) ON DELETE RESTRICT
"""

_TICKET_EMPTY_EVENT_FK = """
ALTER TABLE procurement.weighbridge_ticket
    ADD CONSTRAINT fk_weighbridge_ticket_empty_event_org
    FOREIGN KEY (organization_id, empty_weighment_event_id)
    REFERENCES procurement.weighment_event (organization_id, id) ON DELETE RESTRICT
"""

_INDEXES = (
    """CREATE INDEX ix_weighbridge_station_org_branch
       ON procurement.weighbridge_station (organization_id, branch_id)""",
    """CREATE INDEX ix_weighbridge_station_org_active
       ON procurement.weighbridge_station (organization_id, is_active)""",
    """CREATE INDEX ix_gate_entry_org_status
       ON procurement.gate_entry (organization_id, status)""",
    """CREATE INDEX ix_gate_entry_org_branch_status
       ON procurement.gate_entry (organization_id, branch_id, status)""",
    """CREATE INDEX ix_gate_entry_org_transporter
       ON procurement.gate_entry (organization_id, transporter_party_id)""",
    """CREATE INDEX ix_gate_entry_org_supplier
       ON procurement.gate_entry (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_gate_entry_org_arrival
       ON procurement.gate_entry (organization_id, arrival_at)""",
    """CREATE INDEX ix_gate_entry_org_contract
       ON procurement.gate_entry (organization_id, contract_id)""",
    """CREATE INDEX ix_gate_entry_org_purchase_order
       ON procurement.gate_entry (organization_id, purchase_order_id)""",
    """CREATE UNIQUE INDEX uq_gate_entry_active_vehicle
       ON procurement.gate_entry
       (organization_id, branch_id, vehicle_registration_normalized)
       WHERE status NOT IN ('departed','cancelled')""",
    """CREATE INDEX ix_weighbridge_ticket_org_status
       ON procurement.weighbridge_ticket (organization_id, status)""",
    """CREATE INDEX ix_weighbridge_ticket_org_branch_status
       ON procurement.weighbridge_ticket (organization_id, branch_id, status)""",
    """CREATE INDEX ix_weighbridge_ticket_gate_entry
       ON procurement.weighbridge_ticket (organization_id, gate_entry_id)""",
    """CREATE INDEX ix_weighbridge_ticket_station
       ON procurement.weighbridge_ticket (organization_id, station_id)""",
    """CREATE INDEX ix_weighbridge_ticket_org_finalized
       ON procurement.weighbridge_ticket (organization_id, finalized_at)""",
    """CREATE UNIQUE INDEX uq_weighbridge_ticket_one_active_per_entry
       ON procurement.weighbridge_ticket (organization_id, gate_entry_id)
       WHERE status <> 'voided'""",
    """CREATE UNIQUE INDEX uq_weighbridge_ticket_one_replacement
       ON procurement.weighbridge_ticket (organization_id, replaces_ticket_id)
       WHERE replaces_ticket_id IS NOT NULL""",
    """CREATE INDEX ix_weighment_event_ticket
       ON procurement.weighment_event (organization_id, ticket_id)""",
    """CREATE INDEX ix_weighment_event_org_branch_recorded
       ON procurement.weighment_event (organization_id, branch_id, recorded_at)""",
    """CREATE INDEX ix_weighment_event_station
       ON procurement.weighment_event (organization_id, station_id)""",
    """CREATE INDEX ix_weighment_event_gate_entry
       ON procurement.weighment_event (organization_id, gate_entry_id)""",
    """CREATE UNIQUE INDEX uq_weighment_event_active_role
       ON procurement.weighment_event (ticket_id, measurement_role)
       WHERE is_active""",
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
        "01936f00-0000-7000-8000-0000000005d1",
        "procurement:gate_entries.read",
        "List and view gate entries.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d2",
        "procurement:gate_entries.register",
        "Register, update, and cancel gate entries and procurement references.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d3",
        "procurement:gate_entries.depart",
        "Record vehicle departure from the mill.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d4",
        "procurement:weighbridge_stations.read",
        "List and view weighbridge stations.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d5",
        "procurement:weighbridge_stations.manage",
        "Create, update, activate, and deactivate weighbridge stations.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d6",
        "procurement:weighbridge_tickets.read",
        "List and view weighbridge tickets and measurement history.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d7",
        "procurement:weighbridge_tickets.create",
        "Create weighbridge tickets and replacement tickets.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d8",
        "procurement:weighbridge_tickets.weigh",
        "Record loaded and empty weighment events.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005d9",
        "procurement:weighbridge_tickets.reweigh",
        "Record a controlled reweigh superseding an active measurement.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005da",
        "procurement:weighbridge_tickets.finalize",
        "Finalize a weighbridge ticket and calculate physical net load.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005db",
        "procurement:weighbridge_tickets.void",
        "Void a weighbridge ticket with a reason.",
    ),
    (
        "01936f00-0000-7000-8000-0000000005dc",
        "procurement:operations.read",
        "View bounded gate and weighbridge operational queries.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS procurement"))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_DROP))
    op.execute(sa.text(_DOCUMENT_SEQUENCE_ADD))
    op.execute(sa.text(_STATION))
    op.execute(sa.text(_GATE_ENTRY))
    op.execute(sa.text(_TICKET))
    op.execute(sa.text(_WEIGHMENT_EVENT))
    op.execute(sa.text(_TICKET_LOADED_EVENT_FK))
    op.execute(sa.text(_TICKET_EMPTY_EVENT_FK))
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


TICKET_LOADED_FK_DROP = """
ALTER TABLE procurement.weighbridge_ticket
    DROP CONSTRAINT fk_weighbridge_ticket_loaded_event_org
"""

TICKET_EMPTY_FK_DROP = """
ALTER TABLE procurement.weighbridge_ticket
    DROP CONSTRAINT fk_weighbridge_ticket_empty_event_org
"""

DOCUMENT_SEQUENCE_DROP_0037 = """
ALTER TABLE procurement.document_sequence
    DROP CONSTRAINT ck_document_sequence_document_type_allowed
"""

DOCUMENT_SEQUENCE_RESTORE = """
ALTER TABLE procurement.document_sequence
    ADD CONSTRAINT ck_document_sequence_document_type_allowed
    CHECK (document_type IN ('contract','purchase_order'))
"""


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(sa.text(TICKET_LOADED_FK_DROP))
    op.execute(sa.text(TICKET_EMPTY_FK_DROP))
    op.execute(sa.text("DROP TABLE procurement.weighment_event"))
    op.execute(sa.text("DROP TABLE procurement.weighbridge_ticket"))
    op.execute(sa.text("DROP TABLE procurement.gate_entry"))
    op.execute(sa.text("DROP TABLE procurement.weighbridge_station"))
    op.execute(sa.text(DOCUMENT_SEQUENCE_DROP_0037))
    op.execute(sa.text(DOCUMENT_SEQUENCE_RESTORE))
