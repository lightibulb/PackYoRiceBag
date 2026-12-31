"""Procurement read services and view builders.

Application owns infrastructure imports so routes stay thin (P0.2 D6). Reads are
organization-bounded; a foreign document is indistinguishable from a missing one.
Alpha: no writes/commits and no audit events for reads (P1.4 read policy).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.application.allocation import (
    allocated_by_contract_line,
    remaining_for_contract_line,
)
from pyrb.modules.procurement.application.dto import (
    ContractDetailView,
    ContractLineView,
    ContractView,
    GateEntryDetailView,
    GateEntryView,
    PurchaseOrderDetailView,
    PurchaseOrderLineView,
    PurchaseOrderView,
    WeighbridgeStationView,
    WeighbridgeTicketDetailView,
    WeighbridgeTicketView,
    WeighmentEventView,
)
from pyrb.modules.procurement.domain.errors import (
    ContractNotFoundError,
    GateEntryNotFoundError,
    ProcurementInvalidError,
    PurchaseOrderNotFoundError,
    WeighbridgeStationNotFoundError,
    WeighbridgeTicketNotFoundError,
)
from pyrb.modules.procurement.domain.receipt_rules import (
    allowed_commitment_kg,
    quantize_kg,
    remaining_receivable_kg,
)
from pyrb.modules.procurement.domain.rules import CONTRACT_STATUSES, PO_STATUSES
from pyrb.modules.procurement.domain.weighbridge_rules import (
    GATE_ENTRY_STATUSES,
    TICKET_STATUSES,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
    GateEntryRepository,
    PurchaseOrderLineRepository,
    PurchaseOrderRepository,
    WeighbridgeStationRepository,
    WeighbridgeTicketRepository,
    WeighmentEventRepository,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeStation,
    WeighbridgeTicket,
    WeighmentEvent,
)


def contract_view(row: Contract) -> ContractView:
    return ContractView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        contract_number=row.contract_number,
        supplier_party_id=row.supplier_party_id,
        contract_date=row.contract_date,
        effective_date=row.effective_date,
        expiry_date=row.expiry_date,
        currency=row.currency,
        status=row.status,
        external_ref=row.external_ref,
        notes=row.notes,
        delivery_terms=row.delivery_terms,
        payment_terms=row.payment_terms,
        commercial_terms=row.commercial_terms,
        revision=row.revision,
        version=row.version,
        total_amount=Decimal(row.total_amount),
        submitted_at=row.submitted_at,
        submitted_by_id=row.submitted_by_id,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        closed_at=row.closed_at,
        closed_by_id=row.closed_by_id,
        close_reason=row.close_reason,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def _received_progress_kg(
    *,
    dimension_code: str,
    quantity: Decimal,
    unit_factor: Decimal,
    tolerance_percent: Decimal | None,
    received_kg: Decimal,
) -> tuple[Decimal, Decimal]:
    if dimension_code != "mass":
        return Decimal("0"), Decimal("0")
    allowed = allowed_commitment_kg(quantity, unit_factor, tolerance_percent=tolerance_percent)
    remaining = remaining_receivable_kg(allowed, received_kg)
    if remaining < 0:
        remaining = Decimal("0")
    return quantize_kg(received_kg), quantize_kg(remaining)


def contract_line_view(
    row: ContractLine,
    *,
    allocated_quantity: Decimal,
    received_quantity_kg: Decimal = Decimal("0"),
) -> ContractLineView:
    remaining = remaining_for_contract_line(row, allocated_quantity)
    received_display, remaining_receivable = _received_progress_kg(
        dimension_code=row.dimension_code,
        quantity=Decimal(row.contracted_quantity),
        unit_factor=Decimal(row.unit_factor_snapshot),
        tolerance_percent=None
        if row.quantity_tolerance_percent is None
        else Decimal(row.quantity_tolerance_percent),
        received_kg=received_quantity_kg,
    )
    return ContractLineView(
        id=row.id,
        contract_id=row.contract_id,
        line_number=row.line_number,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contracted_quantity=Decimal(row.contracted_quantity),
        unit_id=row.unit_id,
        unit_code_snapshot=row.unit_code_snapshot,
        unit_factor_snapshot=Decimal(row.unit_factor_snapshot),
        price_basis_quantity=Decimal(row.price_basis_quantity),
        price_basis_unit_id=row.price_basis_unit_id,
        price_basis_unit_code_snapshot=row.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(row.price_basis_unit_factor_snapshot),
        dimension_code=row.dimension_code,
        unit_price=Decimal(row.unit_price),
        quantity_tolerance_percent=None
        if row.quantity_tolerance_percent is None
        else Decimal(row.quantity_tolerance_percent),
        delivery_window_start_date=row.delivery_window_start_date,
        delivery_window_end_date=row.delivery_window_end_date,
        commercial_notes=row.commercial_notes,
        line_amount=Decimal(row.line_amount),
        calculation_trace=dict(row.calculation_trace),
        allocated_quantity=allocated_quantity,
        remaining_quantity=remaining,
        received_quantity_kg=received_display,
        remaining_receivable_quantity_kg=remaining_receivable,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def contract_detail_view(session: SASession, row: Contract) -> ContractDetailView:
    lines = ContractLineRepository(session).list_for_contract(row.id, row.organization_id)
    allocated = allocated_by_contract_line(session, row.organization_id, row.id, lines)
    received = PurchaseReceiptRepository(session).received_kg_by_contract_lines(
        row.organization_id, [line.id for line in lines]
    )
    return ContractDetailView(
        contract=contract_view(row),
        lines=tuple(
            contract_line_view(
                line,
                allocated_quantity=allocated.get(line.id, Decimal("0")),
                received_quantity_kg=received.get(line.id, Decimal("0")),
            )
            for line in lines
        ),
    )


def purchase_order_view(row: PurchaseOrder) -> PurchaseOrderView:
    return PurchaseOrderView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        order_number=row.order_number,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        order_date=row.order_date,
        expected_delivery_date=row.expected_delivery_date,
        delivery_window_start_date=row.delivery_window_start_date,
        delivery_window_end_date=row.delivery_window_end_date,
        currency=row.currency,
        status=row.status,
        external_ref=row.external_ref,
        notes=row.notes,
        delivery_terms=row.delivery_terms,
        payment_terms=row.payment_terms,
        commercial_terms=row.commercial_terms,
        version=row.version,
        total_amount=Decimal(row.total_amount),
        submitted_at=row.submitted_at,
        submitted_by_id=row.submitted_by_id,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def purchase_order_line_view(
    row: PurchaseOrderLine,
    *,
    received_quantity_kg: Decimal = Decimal("0"),
) -> PurchaseOrderLineView:
    received_display, remaining_receivable = _received_progress_kg(
        dimension_code=row.dimension_code,
        quantity=Decimal(row.ordered_quantity),
        unit_factor=Decimal(row.unit_factor_snapshot),
        tolerance_percent=None,
        received_kg=received_quantity_kg,
    )
    return PurchaseOrderLineView(
        id=row.id,
        purchase_order_id=row.purchase_order_id,
        line_number=row.line_number,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contract_line_id=row.contract_line_id,
        ordered_quantity=Decimal(row.ordered_quantity),
        unit_id=row.unit_id,
        unit_code_snapshot=row.unit_code_snapshot,
        unit_factor_snapshot=Decimal(row.unit_factor_snapshot),
        price_basis_quantity=Decimal(row.price_basis_quantity),
        price_basis_unit_id=row.price_basis_unit_id,
        price_basis_unit_code_snapshot=row.price_basis_unit_code_snapshot,
        price_basis_unit_factor_snapshot=Decimal(row.price_basis_unit_factor_snapshot),
        dimension_code=row.dimension_code,
        unit_price=Decimal(row.unit_price),
        line_amount=Decimal(row.line_amount),
        calculation_trace=dict(row.calculation_trace),
        expected_delivery_date=row.expected_delivery_date,
        commercial_terms=row.commercial_terms,
        received_quantity_kg=received_display,
        remaining_receivable_quantity_kg=remaining_receivable,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def purchase_order_detail_view(session: SASession, row: PurchaseOrder) -> PurchaseOrderDetailView:
    lines = PurchaseOrderLineRepository(session).list_for_order(row.id, row.organization_id)
    received = PurchaseReceiptRepository(session).received_kg_by_po_lines(
        row.organization_id, [line.id for line in lines]
    )
    return PurchaseOrderDetailView(
        purchase_order=purchase_order_view(row),
        lines=tuple(
            purchase_order_line_view(
                line,
                received_quantity_kg=received.get(line.id, Decimal("0")),
            )
            for line in lines
        ),
    )


def get_contract(session: SASession, contract_id: uuid.UUID, org_id: uuid.UUID) -> ContractView:
    row = ContractRepository(session).get_in_org(contract_id, org_id)
    if row is None:
        raise ContractNotFoundError()
    return contract_view(row)


def get_contract_detail(
    session: SASession, contract_id: uuid.UUID, org_id: uuid.UUID
) -> ContractDetailView:
    row = ContractRepository(session).get_in_org(contract_id, org_id)
    if row is None:
        raise ContractNotFoundError()
    return contract_detail_view(session, row)


def list_contracts(
    session: SASession,
    org_id: uuid.UUID,
    *,
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    contract_number: str | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ContractView]:
    if status is not None and status not in CONTRACT_STATUSES:
        raise ProcurementInvalidError("Unknown contract status filter.")
    rows = ContractRepository(session).list_in_org(
        org_id,
        supplier_party_id=supplier_party_id,
        status=status,
        contract_number=contract_number,
        branch_id=branch_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [contract_view(row) for row in rows]


def get_purchase_order(
    session: SASession, po_id: uuid.UUID, org_id: uuid.UUID
) -> PurchaseOrderView:
    row = PurchaseOrderRepository(session).get_in_org(po_id, org_id)
    if row is None:
        raise PurchaseOrderNotFoundError()
    return purchase_order_view(row)


def get_purchase_order_detail(
    session: SASession, po_id: uuid.UUID, org_id: uuid.UUID
) -> PurchaseOrderDetailView:
    row = PurchaseOrderRepository(session).get_in_org(po_id, org_id)
    if row is None:
        raise PurchaseOrderNotFoundError()
    return purchase_order_detail_view(session, row)


def list_purchase_orders(
    session: SASession,
    org_id: uuid.UUID,
    *,
    supplier_party_id: uuid.UUID | None = None,
    status: str | None = None,
    order_number: str | None = None,
    contract_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PurchaseOrderView]:
    if status is not None and status not in PO_STATUSES:
        raise ProcurementInvalidError("Unknown purchase order status filter.")
    rows = PurchaseOrderRepository(session).list_in_org(
        org_id,
        supplier_party_id=supplier_party_id,
        status=status,
        order_number=order_number,
        contract_id=contract_id,
        branch_id=branch_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [purchase_order_view(row) for row in rows]


# --- P3.2: weighbridge station views ---


def station_view(row: WeighbridgeStation) -> WeighbridgeStationView:
    return WeighbridgeStationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def get_station(
    session: SASession, station_id: uuid.UUID, org_id: uuid.UUID
) -> WeighbridgeStationView:
    row = WeighbridgeStationRepository(session).get_in_org(station_id, org_id)
    if row is None:
        raise WeighbridgeStationNotFoundError()
    return station_view(row)


def list_stations(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    code: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[WeighbridgeStationView]:
    rows = WeighbridgeStationRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        is_active=is_active,
        code=code,
        limit=limit,
        offset=offset,
    )
    return [station_view(row) for row in rows]


# --- P3.2: gate entry views ---


def gate_entry_view(row: GateEntry) -> GateEntryView:
    return GateEntryView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        gate_entry_number=row.gate_entry_number,
        vehicle_registration_display=row.vehicle_registration_display,
        vehicle_registration_normalized=row.vehicle_registration_normalized,
        vehicle_type=row.vehicle_type,
        trailer_registration=row.trailer_registration,
        trailer_registration_normalized=row.trailer_registration_normalized,
        transporter_party_id=row.transporter_party_id,
        supplier_party_id=row.supplier_party_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        purchase_order_line_id=row.purchase_order_line_id,
        expected_product_id=row.expected_product_id,
        expected_product_variant_id=row.expected_product_variant_id,
        entry_purpose=row.entry_purpose,
        remarks=row.remarks,
        status=row.status,
        arrival_at=row.arrival_at,
        departure_at=row.departure_at,
        departed_by_id=row.departed_by_id,
        cancelled_at=row.cancelled_at,
        cancelled_by_id=row.cancelled_by_id,
        cancel_reason=row.cancel_reason,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def _ticket_view(row: WeighbridgeTicket) -> WeighbridgeTicketView:
    return WeighbridgeTicketView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        gate_entry_id=row.gate_entry_id,
        ticket_number=row.ticket_number,
        station_id=row.station_id,
        status=row.status,
        replaces_ticket_id=row.replaces_ticket_id,
        loaded_weighment_event_id=row.loaded_weighment_event_id,
        empty_weighment_event_id=row.empty_weighment_event_id,
        loaded_weight_canonical=None
        if row.loaded_weight_canonical is None
        else Decimal(row.loaded_weight_canonical),
        empty_weight_canonical=None
        if row.empty_weight_canonical is None
        else Decimal(row.empty_weight_canonical),
        net_load_weight=None if row.net_load_weight is None else Decimal(row.net_load_weight),
        net_load_unit_code=row.net_load_unit_code,
        finalized_at=row.finalized_at,
        finalized_by_id=row.finalized_by_id,
        voided_at=row.voided_at,
        voided_by_id=row.voided_by_id,
        void_reason=row.void_reason,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def _event_view(row: WeighmentEvent) -> WeighmentEventView:
    return WeighmentEventView(
        id=row.id,
        ticket_id=row.ticket_id,
        gate_entry_id=row.gate_entry_id,
        station_id=row.station_id,
        measurement_role=row.measurement_role,
        sequence_no=row.sequence_no,
        weight_value=Decimal(row.weight_value),
        unit_id=row.unit_id,
        unit_code_snapshot=row.unit_code_snapshot,
        unit_factor_snapshot=Decimal(row.unit_factor_snapshot),
        dimension_code=row.dimension_code,
        canonical_weight=Decimal(row.canonical_weight),
        entry_source=row.entry_source,
        is_active=row.is_active,
        supersedes_event_id=row.supersedes_event_id,
        reweigh_reason=row.reweigh_reason,
        measured_at=row.measured_at,
        recorded_at=row.recorded_at,
        recorded_by_id=row.recorded_by_id,
    )


def get_gate_entry(
    session: SASession, gate_entry_id: uuid.UUID, org_id: uuid.UUID
) -> GateEntryView:
    row = GateEntryRepository(session).get_in_org(gate_entry_id, org_id)
    if row is None:
        raise GateEntryNotFoundError()
    return gate_entry_view(row)


def list_gate_entries(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    transporter_party_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
    gate_entry_number: str | None = None,
    vehicle_registration_normalized: str | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    arrival_from: datetime | None = None,
    arrival_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[GateEntryView]:
    if status is not None and status not in GATE_ENTRY_STATUSES:
        raise ProcurementInvalidError("Unknown gate entry status filter.")
    if statuses is not None:
        unknown = set(statuses) - GATE_ENTRY_STATUSES
        if unknown:
            raise ProcurementInvalidError("Unknown gate entry status filter.")
    rows = GateEntryRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        transporter_party_id=transporter_party_id,
        status=status,
        statuses=statuses,
        gate_entry_number=gate_entry_number,
        vehicle_registration_normalized=vehicle_registration_normalized,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        arrival_from=arrival_from,
        arrival_to=arrival_to,
        limit=limit,
        offset=offset,
    )
    return [gate_entry_view(row) for row in rows]


def list_incomplete_gate_entries(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[GateEntryView]:
    rows = GateEntryRepository(session).list_incomplete_in_org(
        org_id, branch_id=branch_id, limit=limit, offset=offset
    )
    return [gate_entry_view(row) for row in rows]


# --- P3.2: ticket views ---


def get_ticket(
    session: SASession, ticket_id: uuid.UUID, org_id: uuid.UUID
) -> WeighbridgeTicketView:
    row = WeighbridgeTicketRepository(session).get_in_org(ticket_id, org_id)
    if row is None:
        raise WeighbridgeTicketNotFoundError()
    return _ticket_view(row)


def list_tickets(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    vehicle_registration_normalized: str | None = None,
    gate_entry_id: uuid.UUID | None = None,
    gate_entry_number: str | None = None,
    ticket_number: str | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    station_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
    arrival_from: datetime | None = None,
    arrival_to: datetime | None = None,
    finalized_from: datetime | None = None,
    finalized_to: datetime | None = None,
    voided_from: datetime | None = None,
    voided_to: datetime | None = None,
    exclude_active_inspection: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[WeighbridgeTicketView]:
    if status is not None and status not in TICKET_STATUSES:
        raise ProcurementInvalidError("Unknown weighbridge ticket status filter.")
    if statuses is not None:
        unknown = set(statuses) - TICKET_STATUSES
        if unknown:
            raise ProcurementInvalidError("Unknown weighbridge ticket status filter.")
    rows = WeighbridgeTicketRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        vehicle_registration_normalized=vehicle_registration_normalized,
        gate_entry_id=gate_entry_id,
        gate_entry_number=gate_entry_number,
        ticket_number=ticket_number,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        station_id=station_id,
        status=status,
        statuses=statuses,
        arrival_from=arrival_from,
        arrival_to=arrival_to,
        finalized_from=finalized_from,
        finalized_to=finalized_to,
        voided_from=voided_from,
        voided_to=voided_to,
        exclude_active_inspection=exclude_active_inspection,
        limit=limit,
        offset=offset,
    )
    return [_ticket_view(row) for row in rows]


def get_replacement_ticket(
    session: SASession,
    ticket_id: uuid.UUID,
    org_id: uuid.UUID,
) -> WeighbridgeTicketView:
    row = WeighbridgeTicketRepository(session).replacement_for_source(ticket_id, org_id)
    if row is None:
        raise WeighbridgeTicketNotFoundError()
    return _ticket_view(row)


def get_ticket_detail(
    session: SASession,
    ticket_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    measurement_limit: int = 50,
    measurement_offset: int = 0,
) -> WeighbridgeTicketDetailView:
    ticket_row = WeighbridgeTicketRepository(session).get_in_org(ticket_id, org_id)
    if ticket_row is None:
        raise WeighbridgeTicketNotFoundError()
    gate_row = GateEntryRepository(session).get_in_org(
        ticket_row.gate_entry_id, ticket_row.organization_id
    )
    if gate_row is None:
        raise GateEntryNotFoundError()
    events = WeighmentEventRepository(session).list_for_ticket(
        ticket_id,
        org_id,
        limit=measurement_limit,
        offset=measurement_offset,
    )
    return WeighbridgeTicketDetailView(
        ticket=_ticket_view(ticket_row),
        gate_entry=gate_entry_view(gate_row),
        measurements=tuple(_event_view(event) for event in events),
    )


def list_measurements(
    session: SASession,
    ticket_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[WeighmentEventView]:
    ticket_row = WeighbridgeTicketRepository(session).get_in_org(ticket_id, org_id)
    if ticket_row is None:
        raise WeighbridgeTicketNotFoundError()
    events = WeighmentEventRepository(session).list_for_ticket(
        ticket_id, org_id, limit=limit, offset=offset
    )
    return [_event_view(event) for event in events]


def get_gate_entry_detail(
    session: SASession,
    gate_entry_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    measurement_limit: int = 50,
    measurement_offset: int = 0,
) -> GateEntryDetailView:
    gate_row = GateEntryRepository(session).get_in_org(gate_entry_id, org_id)
    if gate_row is None:
        raise GateEntryNotFoundError()
    ticket_row = WeighbridgeTicketRepository(session).active_for_gate_entry(gate_entry_id, org_id)
    events = (
        WeighmentEventRepository(session).list_for_ticket(
            ticket_row.id,
            org_id,
            limit=measurement_limit,
            offset=measurement_offset,
        )
        if ticket_row is not None
        else []
    )
    return GateEntryDetailView(
        gate_entry=gate_entry_view(gate_row),
        ticket=None if ticket_row is None else _ticket_view(ticket_row),
        measurements=tuple(_event_view(event) for event in events),
    )
