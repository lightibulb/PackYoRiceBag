"""Procurement read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class ContractLineView:
    id: uuid.UUID
    contract_id: uuid.UUID
    line_number: int
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contracted_quantity: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None
    delivery_window_start_date: date | None
    delivery_window_end_date: date | None
    commercial_notes: str | None
    line_amount: Decimal
    calculation_trace: dict[str, str]
    allocated_quantity: Decimal
    remaining_quantity: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ContractView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    contract_number: str
    supplier_party_id: uuid.UUID
    contract_date: date
    effective_date: date
    expiry_date: date
    currency: str
    status: str
    external_ref: str | None
    notes: str | None
    delivery_terms: str | None
    payment_terms: str | None
    commercial_terms: str | None
    revision: int
    version: int
    total_amount: Decimal
    submitted_at: datetime | None
    submitted_by_id: uuid.UUID | None
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    closed_at: datetime | None
    closed_by_id: uuid.UUID | None
    close_reason: str | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class ContractDetailView:
    contract: ContractView
    lines: tuple[ContractLineView, ...]


@dataclass(frozen=True)
class PurchaseOrderLineView:
    id: uuid.UUID
    purchase_order_id: uuid.UUID
    line_number: int
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    contract_line_id: uuid.UUID | None
    ordered_quantity: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    price_basis_unit_code_snapshot: str
    price_basis_unit_factor_snapshot: Decimal
    dimension_code: str
    unit_price: Decimal
    line_amount: Decimal
    calculation_trace: dict[str, str]
    expected_delivery_date: date | None
    commercial_terms: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PurchaseOrderView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    order_number: str
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None
    order_date: date
    expected_delivery_date: date | None
    delivery_window_start_date: date | None
    delivery_window_end_date: date | None
    currency: str
    status: str
    external_ref: str | None
    notes: str | None
    delivery_terms: str | None
    payment_terms: str | None
    commercial_terms: str | None
    version: int
    total_amount: Decimal
    submitted_at: datetime | None
    submitted_by_id: uuid.UUID | None
    approved_at: datetime | None
    approved_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class PurchaseOrderDetailView:
    purchase_order: PurchaseOrderView
    lines: tuple[PurchaseOrderLineView, ...]


# --- P3.2: gate entry, weighbridge station, ticket, and measurement views ---


@dataclass(frozen=True)
class WeighbridgeStationView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class GateEntryView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    gate_entry_number: str
    vehicle_registration_display: str
    vehicle_registration_normalized: str
    vehicle_type: str | None
    trailer_registration: str | None
    trailer_registration_normalized: str | None
    transporter_party_id: uuid.UUID | None
    supplier_party_id: uuid.UUID | None
    contract_id: uuid.UUID | None
    purchase_order_id: uuid.UUID | None
    purchase_order_line_id: uuid.UUID | None
    expected_product_id: uuid.UUID | None
    expected_product_variant_id: uuid.UUID | None
    entry_purpose: str | None
    remarks: str | None
    status: str
    arrival_at: datetime
    departure_at: datetime | None
    departed_by_id: uuid.UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: uuid.UUID | None
    cancel_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class WeighmentEventView:
    id: uuid.UUID
    ticket_id: uuid.UUID
    gate_entry_id: uuid.UUID
    station_id: uuid.UUID
    measurement_role: str
    sequence_no: int
    weight_value: Decimal
    unit_id: uuid.UUID
    unit_code_snapshot: str
    unit_factor_snapshot: Decimal
    dimension_code: str
    canonical_weight: Decimal
    entry_source: str
    is_active: bool
    supersedes_event_id: uuid.UUID | None
    reweigh_reason: str | None
    measured_at: datetime
    recorded_at: datetime
    recorded_by_id: uuid.UUID


@dataclass(frozen=True)
class WeighbridgeTicketView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    gate_entry_id: uuid.UUID
    ticket_number: str
    station_id: uuid.UUID
    status: str
    replaces_ticket_id: uuid.UUID | None
    loaded_weighment_event_id: uuid.UUID | None
    empty_weighment_event_id: uuid.UUID | None
    loaded_weight_canonical: Decimal | None
    empty_weight_canonical: Decimal | None
    net_load_weight: Decimal | None
    net_load_unit_code: str | None
    finalized_at: datetime | None
    finalized_by_id: uuid.UUID | None
    voided_at: datetime | None
    voided_by_id: uuid.UUID | None
    void_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID


@dataclass(frozen=True)
class GateEntryDetailView:
    gate_entry: GateEntryView
    ticket: WeighbridgeTicketView | None
    measurements: tuple[WeighmentEventView, ...]


@dataclass(frozen=True)
class WeighbridgeTicketDetailView:
    ticket: WeighbridgeTicketView
    gate_entry: GateEntryView
    measurements: tuple[WeighmentEventView, ...]
