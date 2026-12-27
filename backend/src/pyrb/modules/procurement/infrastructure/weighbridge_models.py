"""Gate-entry and weighbridge ORM models (P3.2). Schema: procurement.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>. Composite FKs bind every child to a parent in the SAME
organization and branch where scoped. No relationships are declared.
Finalized ticket result columns are derived from active weighment events at
finalization and protected by same-row CHECK invariants.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class WeighbridgeStation(Base):
    __tablename__ = "weighbridge_station"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_weighbridge_station_org_id"),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "id",
            name="uq_weighbridge_station_branch_id",
        ),
        UniqueConstraint("organization_id", "code", name="uq_weighbridge_station_org_code"),
        CheckConstraint("length(code) > 0", name="code_not_empty"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_weighbridge_station_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_weighbridge_station_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_station_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_station_updated_by",
            ondelete="RESTRICT",
        ),
        Index("ix_weighbridge_station_org_branch", "organization_id", "branch_id"),
        Index("ix_weighbridge_station_org_active", "organization_id", "is_active"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class GateEntry(Base):
    __tablename__ = "gate_entry"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_gate_entry_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_gate_entry_branch_id"),
        UniqueConstraint("organization_id", "gate_entry_number", name="uq_gate_entry_org_number"),
        CheckConstraint(
            "status IN ('registered','weighing','weighment_completed','departed','cancelled')",
            name="status_allowed",
        ),
        CheckConstraint("length(vehicle_registration_display) > 0", name="vehicle_display"),
        CheckConstraint("length(vehicle_registration_normalized) > 0", name="vehicle_norm"),
        CheckConstraint(
            "(trailer_registration IS NULL) = (trailer_registration_normalized IS NULL)",
            name="trailer_pair",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "status <> 'departed' OR (departure_at IS NOT NULL AND departed_by_id IS NOT NULL)",
            name="departure_fields",
        ),
        CheckConstraint(
            "status <> 'cancelled' OR (cancelled_at IS NOT NULL "
            "AND cancelled_by_id IS NOT NULL AND cancel_reason IS NOT NULL)",
            name="cancel_fields",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_gate_entry_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_gate_entry_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "transporter_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_gate_entry_transporter_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_gate_entry_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_gate_entry_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "contract_id"],
            [
                "procurement.contract.organization_id",
                "procurement.contract.branch_id",
                "procurement.contract.id",
            ],
            name="fk_gate_entry_contract_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_gate_entry_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "purchase_order_id"],
            [
                "procurement.purchase_order.organization_id",
                "procurement.purchase_order.branch_id",
                "procurement.purchase_order.id",
            ],
            name="fk_gate_entry_purchase_order_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_line_id"],
            [
                "procurement.purchase_order_line.organization_id",
                "procurement.purchase_order_line.id",
            ],
            name="fk_gate_entry_po_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "expected_product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_gate_entry_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "expected_product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_gate_entry_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_gate_entry_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_gate_entry_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["departed_by_id"],
            ["iam.user.id"],
            name="fk_gate_entry_departed_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_gate_entry_cancelled_by",
            ondelete="RESTRICT",
        ),
        Index("ix_gate_entry_org_status", "organization_id", "status"),
        Index("ix_gate_entry_org_branch_status", "organization_id", "branch_id", "status"),
        Index("ix_gate_entry_org_transporter", "organization_id", "transporter_party_id"),
        Index("ix_gate_entry_org_supplier", "organization_id", "supplier_party_id"),
        Index("ix_gate_entry_org_arrival", "organization_id", "arrival_at"),
        Index("ix_gate_entry_org_contract", "organization_id", "contract_id"),
        Index("ix_gate_entry_org_purchase_order", "organization_id", "purchase_order_id"),
        Index(
            "uq_gate_entry_active_vehicle",
            "organization_id",
            "branch_id",
            "vehicle_registration_normalized",
            unique=True,
            postgresql_where=text("status NOT IN ('departed','cancelled')"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    gate_entry_number: Mapped[str] = mapped_column(String(64), nullable=False)
    vehicle_registration_display: Mapped[str] = mapped_column(String(32), nullable=False)
    vehicle_registration_normalized: Mapped[str] = mapped_column(String(24), nullable=False)
    vehicle_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trailer_registration: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trailer_registration_normalized: Mapped[str | None] = mapped_column(String(24), nullable=True)
    transporter_party_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    supplier_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    expected_product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    expected_product_variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    entry_purpose: Mapped[str | None] = mapped_column(String(64), nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="registered", server_default="registered"
    )
    arrival_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    departure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    departed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class WeighbridgeTicket(Base):
    __tablename__ = "weighbridge_ticket"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_weighbridge_ticket_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_weighbridge_ticket_branch_id"
        ),
        UniqueConstraint(
            "organization_id", "ticket_number", name="uq_weighbridge_ticket_org_number"
        ),
        CheckConstraint(
            "status IN ('open','first_weighment_recorded','ready_for_finalization',"
            "'finalized','voided')",
            name="status_allowed",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "loaded_weight_canonical IS NULL OR loaded_weight_canonical > 0",
            name="loaded_positive",
        ),
        CheckConstraint(
            "empty_weight_canonical IS NULL OR empty_weight_canonical > 0",
            name="empty_positive",
        ),
        CheckConstraint("net_load_weight IS NULL OR net_load_weight > 0", name="net_positive"),
        CheckConstraint(
            "(loaded_weighment_event_id IS NULL) = (loaded_weight_canonical IS NULL) "
            "AND (empty_weighment_event_id IS NULL) = (empty_weight_canonical IS NULL) "
            "AND (loaded_weight_canonical IS NULL) = (empty_weight_canonical IS NULL) "
            "AND (net_load_weight IS NULL) = (loaded_weight_canonical IS NULL)",
            name="result_pair",
        ),
        CheckConstraint(
            "loaded_weight_canonical IS NULL OR (loaded_weight_canonical > empty_weight_canonical "
            "AND net_load_weight = loaded_weight_canonical - empty_weight_canonical)",
            name="result_consistent",
        ),
        CheckConstraint(
            "status <> 'finalized' OR (finalized_at IS NOT NULL AND finalized_by_id IS NOT NULL "
            "AND loaded_weighment_event_id IS NOT NULL AND empty_weighment_event_id IS NOT NULL "
            "AND net_load_unit_code IS NOT NULL)",
            name="finalized_fields",
        ),
        CheckConstraint(
            "status <> 'voided' OR (voided_at IS NOT NULL AND voided_by_id IS NOT NULL "
            "AND void_reason IS NOT NULL)",
            name="void_fields",
        ),
        CheckConstraint(
            "status = 'voided' OR (voided_at IS NULL AND voided_by_id IS NULL "
            "AND void_reason IS NULL)",
            name="void_only_when_voided",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_weighbridge_ticket_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_weighbridge_ticket_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "gate_entry_id"],
            [
                "procurement.gate_entry.organization_id",
                "procurement.gate_entry.branch_id",
                "procurement.gate_entry.id",
            ],
            name="fk_weighbridge_ticket_gate_entry_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "station_id"],
            [
                "procurement.weighbridge_station.organization_id",
                "procurement.weighbridge_station.branch_id",
                "procurement.weighbridge_station.id",
            ],
            name="fk_weighbridge_ticket_station_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "replaces_ticket_id"],
            [
                "procurement.weighbridge_ticket.organization_id",
                "procurement.weighbridge_ticket.branch_id",
                "procurement.weighbridge_ticket.id",
            ],
            name="fk_weighbridge_ticket_replaces_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "loaded_weighment_event_id"],
            ["procurement.weighment_event.organization_id", "procurement.weighment_event.id"],
            name="fk_weighbridge_ticket_loaded_event_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "empty_weighment_event_id"],
            ["procurement.weighment_event.organization_id", "procurement.weighment_event.id"],
            name="fk_weighbridge_ticket_empty_event_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_ticket_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_ticket_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["finalized_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_ticket_finalized_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["voided_by_id"],
            ["iam.user.id"],
            name="fk_weighbridge_ticket_voided_by",
            ondelete="RESTRICT",
        ),
        Index("ix_weighbridge_ticket_org_status", "organization_id", "status"),
        Index(
            "ix_weighbridge_ticket_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index("ix_weighbridge_ticket_gate_entry", "organization_id", "gate_entry_id"),
        Index("ix_weighbridge_ticket_station", "organization_id", "station_id"),
        Index(
            "ix_weighbridge_ticket_org_finalized",
            "organization_id",
            "finalized_at",
        ),
        Index(
            "uq_weighbridge_ticket_one_active_per_entry",
            "organization_id",
            "gate_entry_id",
            unique=True,
            postgresql_where=text("status <> 'voided'"),
        ),
        Index(
            "uq_weighbridge_ticket_one_replacement",
            "organization_id",
            "replaces_ticket_id",
            unique=True,
            postgresql_where=text("replaces_ticket_id IS NOT NULL"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    gate_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ticket_number: Mapped[str] = mapped_column(String(64), nullable=False)
    station_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="open", server_default="open"
    )
    replaces_ticket_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    loaded_weighment_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    empty_weighment_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    loaded_weight_canonical: Mapped[Decimal | None] = mapped_column(Numeric(18, 12), nullable=True)
    empty_weight_canonical: Mapped[Decimal | None] = mapped_column(Numeric(18, 12), nullable=True)
    net_load_weight: Mapped[Decimal | None] = mapped_column(Numeric(18, 12), nullable=True)
    net_load_unit_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finalized_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class WeighmentEvent(Base):
    __tablename__ = "weighment_event"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_weighment_event_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_weighment_event_branch_id"),
        UniqueConstraint("ticket_id", "sequence_no", name="uq_weighment_event_ticket_sequence"),
        CheckConstraint("measurement_role IN ('loaded','empty')", name="role_allowed"),
        CheckConstraint("entry_source IN ('manual')", name="source_allowed"),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint("weight_value > 0", name="weight_positive"),
        CheckConstraint("canonical_weight > 0", name="canonical_positive"),
        CheckConstraint("unit_factor_snapshot > 0", name="factor_positive"),
        CheckConstraint("dimension_code = 'mass'", name="dimension_mass"),
        CheckConstraint(
            "supersedes_event_id IS NULL OR "
            "(reweigh_reason IS NOT NULL AND length(reweigh_reason) > 0)",
            name="reweigh_reason_required",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_weighment_event_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_weighment_event_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "ticket_id"],
            [
                "procurement.weighbridge_ticket.organization_id",
                "procurement.weighbridge_ticket.branch_id",
                "procurement.weighbridge_ticket.id",
            ],
            name="fk_weighment_event_ticket_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "gate_entry_id"],
            [
                "procurement.gate_entry.organization_id",
                "procurement.gate_entry.branch_id",
                "procurement.gate_entry.id",
            ],
            name="fk_weighment_event_gate_entry_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "station_id"],
            [
                "procurement.weighbridge_station.organization_id",
                "procurement.weighbridge_station.branch_id",
                "procurement.weighbridge_station.id",
            ],
            name="fk_weighment_event_station_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_weighment_event_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supersedes_event_id"],
            ["procurement.weighment_event.organization_id", "procurement.weighment_event.id"],
            name="fk_weighment_event_supersedes_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["recorded_by_id"],
            ["iam.user.id"],
            name="fk_weighment_event_recorded_by",
            ondelete="RESTRICT",
        ),
        Index("ix_weighment_event_ticket", "organization_id", "ticket_id"),
        Index(
            "ix_weighment_event_org_branch_recorded",
            "organization_id",
            "branch_id",
            "recorded_at",
        ),
        Index("ix_weighment_event_station", "organization_id", "station_id"),
        Index("ix_weighment_event_gate_entry", "organization_id", "gate_entry_id"),
        Index(
            "uq_weighment_event_active_role",
            "ticket_id",
            "measurement_role",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    gate_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    station_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    measurement_role: Mapped[str] = mapped_column(String(16), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    weight_value: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    unit_code_snapshot: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_factor_snapshot: Mapped[Decimal] = mapped_column(Numeric(24, 12), nullable=False)
    dimension_code: Mapped[str] = mapped_column(String(20), nullable=False)
    canonical_weight: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    entry_source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default="manual"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    supersedes_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reweigh_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    recorded_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
