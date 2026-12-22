"""Weighbridge ticket and measurement command handlers (P3.2).

One handler = one transaction. Tickets are organization/branch scoped and bound
to a single gate-entry visit. Measurements are append-only: reweigh supersedes
an active event rather than overwriting it, and finalization derives a physical
net load from the authoritative active pair.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    ActiveTicketConflictError,
    GateEntryNotFoundError,
    IdempotencyConflictError,
    InvalidTransitionError,
    MeasurementMissingError,
    MeasurementNotFoundError,
    MeasurementRoleConflictError,
    MeasurementSequenceInvalidError,
    MeasurementUnitIncompatibleError,
    StationBranchMismatchError,
    StationUnavailableError,
    TicketFinalizedError,
    TicketReplacementNotAllowedError,
    TicketVoidedError,
    WeighbridgeStationNotFoundError,
    WeighbridgeTicketNotFoundError,
)
from pyrb.modules.procurement.domain.rules import normalize_required_text
from pyrb.modules.procurement.domain.weighbridge_rules import (
    GATE_ENTRY_STATUS_CANCELLED,
    GATE_ENTRY_STATUS_DEPARTED,
    GATE_ENTRY_STATUS_REGISTERED,
    GATE_ENTRY_STATUS_WEIGHING,
    GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
    MASS_CANONICAL_UNIT_CODE,
    MEASUREMENT_ROLE_EMPTY,
    MEASUREMENT_ROLE_LOADED,
    MEASUREMENT_ROLES,
    TICKET_STATUS_FINALIZED,
    TICKET_STATUS_OPEN,
    TICKET_STATUS_VOIDED,
    TICKET_TRANSITIONS,
    assert_transition,
    canonical_weight,
    compute_net_load,
    ticket_status_for_active_roles,
    validate_weight,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    QualityDecisionRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    DocumentSequenceRepository,
    GateEntryRepository,
    IdempotencyRepository,
    WeighbridgeStationRepository,
    WeighbridgeTicketRepository,
    WeighmentEventRepository,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeTicket,
    WeighmentEvent,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_WEIGHBRIDGE_TICKET_CREATED,
    PROCUREMENT_WEIGHBRIDGE_TICKET_FINALIZED,
    PROCUREMENT_WEIGHBRIDGE_TICKET_REPLACEMENT_CREATED,
    PROCUREMENT_WEIGHBRIDGE_TICKET_VOIDED,
    PROCUREMENT_WEIGHMENT_RECORDED,
    PROCUREMENT_WEIGHMENT_REWEIGHED,
    PROCUREMENT_WEIGHMENT_SUPERSEDED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_ACTIVE_TICKET_INDEX = "uq_weighbridge_ticket_one_active_per_entry"
_REPLACEMENT_INDEX = "uq_weighbridge_ticket_one_replacement"
_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"
_MAX_CLOCK_SKEW_SECONDS = 60


def _resource(ticket_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_weighbridge_ticket", id=str(ticket_id))


def _audit_ticket(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    ticket: WeighbridgeTicket,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "ticket_number": ticket.ticket_number,
        "status": ticket.status,
        "gate_entry_id": str(ticket.gate_entry_id),
        "station_id": str(ticket.station_id),
        "branch_id": str(ticket.branch_id),
    }
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=ticket.organization_id,
            branch_id=ticket.branch_id,
            resource=_resource(ticket.id),
            metadata=payload,
        )
    )


def _locked_gate(
    session: SASession, context: AuthorizationContext, gate_entry_id: uuid.UUID
) -> GateEntry:
    gate = GateEntryRepository(session).get_for_update(gate_entry_id, context.org_id)
    if gate is None:
        raise GateEntryNotFoundError()
    return gate


def _locked_ticket_with_gate(
    session: SASession, context: AuthorizationContext, ticket_id: uuid.UUID
) -> tuple[WeighbridgeTicket, GateEntry]:
    """Lock the visit before the ticket, per the documented lock order.

    The gate row is read first to discover the visit id, then locked, then the
    ticket is locked and refreshed. This serializes ticket mutations against
    departure and against each other.
    """
    row = WeighbridgeTicketRepository(session).get_in_org(ticket_id, context.org_id)
    if row is None:
        raise WeighbridgeTicketNotFoundError()
    gate = _locked_gate(session, context, row.gate_entry_id)
    ticket = WeighbridgeTicketRepository(session).get_for_update(ticket_id, context.org_id)
    if ticket is None:
        raise WeighbridgeTicketNotFoundError()
    return ticket, gate


def _validate_measured_at(
    measured_at: datetime,
    *,
    gate: GateEntry,
    not_before: datetime | None = None,
) -> datetime:
    """Apply the documented measurement-time policy.

    Policy: actual measurement time may be entered manually (same weigh/reweigh
    permission), but it must not be in the future, must fall at/after gate
    arrival within a small clock-skew tolerance, and a reweigh must not precede
    the active measurement it supersedes. Server recording time remains
    authoritative and is never taken from the client.
    """
    if measured_at.tzinfo is None:
        measured_at = measured_at.replace(tzinfo=UTC)
    now = datetime.now(UTC)
    tolerance = timedelta(seconds=_MAX_CLOCK_SKEW_SECONDS)
    if measured_at > now:
        raise MeasurementSequenceInvalidError("Measured-at must not be in the future.")
    arrival = gate.arrival_at
    if arrival.tzinfo is None:
        arrival = arrival.replace(tzinfo=UTC)
    if measured_at < arrival - tolerance:
        raise MeasurementSequenceInvalidError(
            "Measured-at must not precede the gate arrival for this visit."
        )
    if not_before is not None:
        superseded_at = (
            not_before if not_before.tzinfo is not None else not_before.replace(tzinfo=UTC)
        )
        if measured_at < superseded_at - tolerance:
            raise MeasurementSequenceInvalidError(
                "A reweigh must not precede the measurement it supersedes."
            )
    return measured_at


def _unit_snapshot_for_weighment(
    session: SASession, org_id: uuid.UUID, unit_id: uuid.UUID
) -> tuple[str, Decimal, str]:
    unit_code, unit_factor, dimension_code = common.unit_snapshot(session, org_id, unit_id)
    if dimension_code != "mass":
        raise MeasurementUnitIncompatibleError()
    return unit_code, unit_factor, dimension_code


def handle_create_ticket(
    session: SASession,
    context: AuthorizationContext,
    *,
    gate_entry_id: uuid.UUID,
    station_id: uuid.UUID,
    replaces_ticket_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> WeighbridgeTicket:
    if not context.has(perms.WEIGHBRIDGE_TICKETS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)

    key = common.normalize_idempotency_key(idempotency_key)
    payload: dict[str, Any] = {
        "gate_entry_id": str(gate_entry_id),
        "station_id": str(station_id),
        "replaces_ticket_id": None if replaces_ticket_id is None else str(replaces_ticket_id),
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.create", key, digest)
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    gate = _locked_gate(session, context, gate_entry_id)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.create", key, digest)
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    if gate.status == GATE_ENTRY_STATUS_CANCELLED:
        raise InvalidTransitionError("Cannot create a ticket for a cancelled visit.")
    if gate.status == GATE_ENTRY_STATUS_DEPARTED:
        raise InvalidTransitionError("Cannot create a ticket for a departed visit.")

    station = WeighbridgeStationRepository(session).get_for_update(station_id, org_id)
    if station is None:
        raise WeighbridgeStationNotFoundError()
    if not station.is_active:
        raise StationUnavailableError()
    if station.branch_id != gate.branch_id:
        raise StationBranchMismatchError()

    if WeighbridgeTicketRepository(session).active_for_gate_entry(gate.id, org_id) is not None:
        raise ActiveTicketConflictError()

    if replaces_ticket_id is not None:
        source = WeighbridgeTicketRepository(session).get_in_org(replaces_ticket_id, org_id)
        if source is None:
            raise WeighbridgeTicketNotFoundError()
        if source.gate_entry_id != gate.id or source.branch_id != gate.branch_id:
            raise TicketReplacementNotAllowedError()
        if source.status != TICKET_STATUS_VOIDED:
            raise TicketReplacementNotAllowedError()
        if (
            WeighbridgeTicketRepository(session).replacement_for_source(replaces_ticket_id, org_id)
            is not None
        ):
            raise TicketReplacementNotAllowedError()

    period_key = str(datetime.now(UTC).year)
    sequence = DocumentSequenceRepository(session).next_number(
        org_id, "weighbridge_ticket", period_key
    )
    ticket = WeighbridgeTicket(
        id=uuid7(),
        organization_id=org_id,
        branch_id=gate.branch_id,
        gate_entry_id=gate.id,
        ticket_number=common.document_number("weighbridge_ticket", period_key, sequence),
        station_id=station.id,
        status=TICKET_STATUS_OPEN,
        replaces_ticket_id=replaces_ticket_id,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    WeighbridgeTicketRepository(session).add(ticket)
    common.idempotency_stage(session, org_id, "weighbridge_ticket.create", key, digest, ticket.id)
    _audit_ticket(
        session,
        context,
        action=(
            PROCUREMENT_WEIGHBRIDGE_TICKET_REPLACEMENT_CREATED
            if replaces_ticket_id is not None
            else PROCUREMENT_WEIGHBRIDGE_TICKET_CREATED
        ),
        ticket=ticket,
        metadata={
            "replaces_ticket_id": None if replaces_ticket_id is None else str(replaces_ticket_id),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            existing = IdempotencyRepository(session).find(org_id, "weighbridge_ticket.create", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            if name == _IDEMPOTENCY_UQ:
                raise IdempotencyConflictError() from exc
        if name == _ACTIVE_TICKET_INDEX:
            raise ActiveTicketConflictError() from exc
        if name == _REPLACEMENT_INDEX:
            raise TicketReplacementNotAllowedError() from exc
        raise
    return ticket


def handle_record_measurement(
    session: SASession,
    context: AuthorizationContext,
    *,
    ticket_id: uuid.UUID,
    measurement_role: str,
    weight_value: Any,
    unit_id: uuid.UUID,
    measured_at: datetime,
    idempotency_key: str | None = None,
) -> WeighmentEvent:
    if not context.has(perms.WEIGHBRIDGE_TICKETS_WEIGH):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)

    measurement_role = common.normalize_required_text(
        measurement_role, field="measurement_role", max_length=16
    )
    if measurement_role not in MEASUREMENT_ROLES:
        from pyrb.modules.procurement.domain.errors import ProcurementInvalidError

        raise ProcurementInvalidError("measurement_role must be 'loaded' or 'empty'.")

    key = common.normalize_idempotency_key(idempotency_key)
    payload: dict[str, Any] = {
        "ticket_id": str(ticket_id),
        "measurement_role": measurement_role,
        "weight_value": str(weight_value),
        "unit_id": str(unit_id),
        "measured_at": measured_at.isoformat()
        if hasattr(measured_at, "isoformat")
        else str(measured_at),
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.weigh", key, digest)
    if existing is not None:
        row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    ticket, gate = _locked_ticket_with_gate(session, context, ticket_id)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.weigh", key, digest)
    if existing is not None:
        row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    if ticket.status == TICKET_STATUS_VOIDED:
        raise TicketVoidedError()
    if ticket.status == TICKET_STATUS_FINALIZED:
        raise TicketFinalizedError()
    if gate.status in (GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_CANCELLED):
        raise InvalidTransitionError("Cannot record a measurement after the visit has ended.")

    if (
        WeighmentEventRepository(session).active_for_role(ticket.id, measurement_role, org_id)
        is not None
    ):
        raise MeasurementRoleConflictError()

    weight = validate_weight(weight_value, field="weight_value")
    unit_code, unit_factor, dimension_code = _unit_snapshot_for_weighment(session, org_id, unit_id)
    measured_at = _validate_measured_at(measured_at, gate=gate)
    canonical = canonical_weight(weight, unit_factor)

    sequence = WeighmentEventRepository(session).next_sequence_no(ticket.id, org_id)
    event = WeighmentEvent(
        id=uuid7(),
        organization_id=org_id,
        branch_id=ticket.branch_id,
        ticket_id=ticket.id,
        gate_entry_id=ticket.gate_entry_id,
        station_id=ticket.station_id,
        measurement_role=measurement_role,
        sequence_no=sequence,
        weight_value=weight,
        unit_id=unit_id,
        unit_code_snapshot=unit_code,
        unit_factor_snapshot=unit_factor,
        dimension_code=dimension_code,
        canonical_weight=canonical,
        entry_source="manual",
        is_active=True,
        supersedes_event_id=None,
        reweigh_reason=None,
        measured_at=measured_at,
        recorded_by_id=context.user_id,
    )
    WeighmentEventRepository(session).add(event)
    # autoflush is disabled (P0.3 D11): flush so the active-role query sees
    # this measurement and advances the ticket status correctly.
    session.flush()

    active_roles = WeighmentEventRepository(session).active_roles(ticket.id, org_id)
    ticket.status = ticket_status_for_active_roles(active_roles)
    ticket.version += 1
    ticket.updated_by_id = context.user_id

    if gate.status == GATE_ENTRY_STATUS_REGISTERED:
        gate.status = GATE_ENTRY_STATUS_WEIGHING
        gate.version += 1
        gate.updated_by_id = context.user_id

    common.idempotency_stage(session, org_id, "weighbridge_ticket.weigh", key, digest, event.id)
    _audit_ticket(
        session,
        context,
        action=PROCUREMENT_WEIGHMENT_RECORDED,
        ticket=ticket,
        metadata={
            "measurement_role": measurement_role,
            "weight_value": format(weight, "f"),
            "unit_code": unit_code,
            "canonical_weight": format(canonical, "f"),
            "sequence_no": sequence,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if name == "uq_weighment_event_active_role":
            raise MeasurementRoleConflictError() from exc
        if key is not None and name == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "weighbridge_ticket.weigh", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        raise
    return event


def handle_reweigh_measurement(
    session: SASession,
    context: AuthorizationContext,
    *,
    ticket_id: uuid.UUID,
    measurement_role: str,
    weight_value: Any,
    unit_id: uuid.UUID,
    measured_at: datetime,
    reweigh_reason: str,
    idempotency_key: str | None = None,
) -> WeighmentEvent:
    if not context.has(perms.WEIGHBRIDGE_TICKETS_REWEIGH):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)

    measurement_role = common.normalize_required_text(
        measurement_role, field="measurement_role", max_length=16
    )
    if measurement_role not in MEASUREMENT_ROLES:
        from pyrb.modules.procurement.domain.errors import ProcurementInvalidError

        raise ProcurementInvalidError("measurement_role must be 'loaded' or 'empty'.")
    cleaned_reason = normalize_required_text(
        reweigh_reason, field="reweigh_reason", max_length=2000
    )

    key = common.normalize_idempotency_key(idempotency_key)
    payload: dict[str, Any] = {
        "ticket_id": str(ticket_id),
        "measurement_role": measurement_role,
        "weight_value": str(weight_value),
        "unit_id": str(unit_id),
        "measured_at": measured_at.isoformat()
        if hasattr(measured_at, "isoformat")
        else str(measured_at),
        "reweigh_reason": cleaned_reason,
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.reweigh", key, digest)
    if existing is not None:
        row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    ticket, gate = _locked_ticket_with_gate(session, context, ticket_id)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.reweigh", key, digest)
    if existing is not None:
        row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    if ticket.status == TICKET_STATUS_VOIDED:
        raise TicketVoidedError()
    if ticket.status == TICKET_STATUS_FINALIZED:
        raise TicketFinalizedError()
    if gate.status in (GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_CANCELLED):
        raise InvalidTransitionError("Cannot reweigh after the visit has ended.")

    existing_active = WeighmentEventRepository(session).active_for_role(
        ticket.id, measurement_role, org_id
    )
    if existing_active is None:
        raise MeasurementNotFoundError()

    weight = validate_weight(weight_value, field="weight_value")
    unit_code, unit_factor, dimension_code = _unit_snapshot_for_weighment(session, org_id, unit_id)
    measured_at = _validate_measured_at(
        measured_at, gate=gate, not_before=existing_active.measured_at
    )
    canonical = canonical_weight(weight, unit_factor)

    # Supersede the previous active event for this role.
    existing_active.is_active = False
    existing_active.supersedes_event_id = None  # remains the root
    existing_active.reweigh_reason = None
    ticket.version += 1
    ticket.updated_by_id = context.user_id

    sequence = WeighmentEventRepository(session).next_sequence_no(ticket.id, org_id)
    event = WeighmentEvent(
        id=uuid7(),
        organization_id=org_id,
        branch_id=ticket.branch_id,
        ticket_id=ticket.id,
        gate_entry_id=ticket.gate_entry_id,
        station_id=ticket.station_id,
        measurement_role=measurement_role,
        sequence_no=sequence,
        weight_value=weight,
        unit_id=unit_id,
        unit_code_snapshot=unit_code,
        unit_factor_snapshot=unit_factor,
        dimension_code=dimension_code,
        canonical_weight=canonical,
        entry_source="manual",
        is_active=True,
        supersedes_event_id=existing_active.id,
        reweigh_reason=cleaned_reason,
        measured_at=measured_at,
        recorded_by_id=context.user_id,
    )
    WeighmentEventRepository(session).add(event)

    _audit_ticket(
        session,
        context,
        action=PROCUREMENT_WEIGHMENT_REWEIGHED,
        ticket=ticket,
        metadata={
            "measurement_role": measurement_role,
            "supersedes_event_id": str(existing_active.id),
            "weight_value": format(weight, "f"),
            "unit_code": unit_code,
            "canonical_weight": format(canonical, "f"),
            "sequence_no": sequence,
        },
    )
    _audit_ticket(
        session,
        context,
        action=PROCUREMENT_WEIGHMENT_SUPERSEDED,
        ticket=ticket,
        metadata={
            "measurement_role": measurement_role,
            "superseded_event_id": str(existing_active.id),
            "superseded_by_event_id": str(event.id),
        },
    )
    common.idempotency_stage(session, org_id, "weighbridge_ticket.reweigh", key, digest, event.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if name == "uq_weighment_event_active_role":
            raise MeasurementRoleConflictError() from exc
        if key is not None and name == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "weighbridge_ticket.reweigh", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = WeighmentEventRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        raise
    return event


def handle_finalize_ticket(
    session: SASession,
    context: AuthorizationContext,
    *,
    ticket_id: uuid.UUID,
    idempotency_key: str | None = None,
    expected_version: int | None = None,
) -> WeighbridgeTicket:
    if not context.has(perms.WEIGHBRIDGE_TICKETS_FINALIZE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)

    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {"ticket_id": str(ticket_id), "expected_version": expected_version}
    )
    existing = common.idempotency_lookup(
        session, org_id, "weighbridge_ticket.finalize", key, digest
    )
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    ticket, gate = _locked_ticket_with_gate(session, context, ticket_id)
    existing = common.idempotency_lookup(
        session, org_id, "weighbridge_ticket.finalize", key, digest
    )
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    common.check_expected_version(ticket.version, expected_version)
    if ticket.status == TICKET_STATUS_VOIDED:
        raise TicketVoidedError()
    if ticket.status == TICKET_STATUS_FINALIZED:
        raise TicketFinalizedError()
    if gate.status in (GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_CANCELLED):
        raise InvalidTransitionError("Cannot finalize a ticket after the visit has ended.")
    assert_transition(ticket.status, TICKET_STATUS_FINALIZED, TICKET_TRANSITIONS)

    active_roles = WeighmentEventRepository(session).active_roles(ticket.id, org_id)
    if active_roles != MEASUREMENT_ROLES:
        raise MeasurementMissingError()

    loaded_event = WeighmentEventRepository(session).active_for_role(
        ticket.id, MEASUREMENT_ROLE_LOADED, org_id
    )
    empty_event = WeighmentEventRepository(session).active_for_role(
        ticket.id, MEASUREMENT_ROLE_EMPTY, org_id
    )
    if loaded_event is None or empty_event is None:
        raise MeasurementMissingError()

    net = compute_net_load(loaded_event.canonical_weight, empty_event.canonical_weight)

    ticket.status = TICKET_STATUS_FINALIZED
    ticket.loaded_weighment_event_id = loaded_event.id
    ticket.empty_weighment_event_id = empty_event.id
    ticket.loaded_weight_canonical = loaded_event.canonical_weight
    ticket.empty_weight_canonical = empty_event.canonical_weight
    ticket.net_load_weight = net
    ticket.net_load_unit_code = MASS_CANONICAL_UNIT_CODE
    ticket.finalized_at = datetime.now(UTC)
    ticket.finalized_by_id = context.user_id
    ticket.updated_by_id = context.user_id
    ticket.version += 1

    if gate.status in (
        GATE_ENTRY_STATUS_REGISTERED,
        GATE_ENTRY_STATUS_WEIGHING,
    ):
        gate.status = GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED
        gate.version += 1
        gate.updated_by_id = context.user_id

    common.idempotency_stage(session, org_id, "weighbridge_ticket.finalize", key, digest, ticket.id)
    _audit_ticket(
        session,
        context,
        action=PROCUREMENT_WEIGHBRIDGE_TICKET_FINALIZED,
        ticket=ticket,
        metadata={
            "loaded_weight_canonical": format(loaded_event.canonical_weight, "f"),
            "empty_weight_canonical": format(empty_event.canonical_weight, "f"),
            "net_load_weight": format(net, "f"),
            "net_load_unit_code": ticket.net_load_unit_code,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "weighbridge_ticket.finalize", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        raise
    return ticket


def handle_void_ticket(
    session: SASession,
    context: AuthorizationContext,
    *,
    ticket_id: uuid.UUID,
    reason: str,
    idempotency_key: str | None = None,
) -> WeighbridgeTicket:
    if not context.has(perms.WEIGHBRIDGE_TICKETS_VOID):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)

    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash({"ticket_id": str(ticket_id), "reason": reason})
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.void", key, digest)
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    ticket, gate = _locked_ticket_with_gate(session, context, ticket_id)
    existing = common.idempotency_lookup(session, org_id, "weighbridge_ticket.void", key, digest)
    if existing is not None:
        row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    if ticket.status == TICKET_STATUS_VOIDED:
        return ticket
    assert_transition(ticket.status, TICKET_STATUS_VOIDED, TICKET_TRANSITIONS)

    cleaned_reason = normalize_required_text(reason, field="void_reason", max_length=2000)

    now = datetime.now(UTC)
    ticket.status = TICKET_STATUS_VOIDED
    ticket.voided_at = now
    ticket.voided_by_id = context.user_id
    ticket.void_reason = cleaned_reason
    ticket.updated_by_id = context.user_id
    ticket.version += 1
    invalidated_quality_decisions = 0
    decision = QualityDecisionRepository(session).get_authoritative_for_ticket_for_update(
        ticket.id, org_id
    )
    if decision is not None and decision.is_authoritative:
        decision.is_authoritative = False
        decision.superseded_at = now
        invalidated_quality_decisions = 1

    # A voided ticket's measurements must never be treated as active evidence.
    # Preserve the rows (append-only history) but clear the active flag.
    events = WeighmentEventRepository(session).list_for_ticket(ticket.id, org_id)
    deactivated = 0
    for event in events:
        if event.is_active:
            event.is_active = False
            deactivated += 1

    if gate.status == GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED:
        gate.status = GATE_ENTRY_STATUS_WEIGHING
        gate.version += 1
        gate.updated_by_id = context.user_id

    common.idempotency_stage(session, org_id, "weighbridge_ticket.void", key, digest, ticket.id)
    _audit_ticket(
        session,
        context,
        action=PROCUREMENT_WEIGHBRIDGE_TICKET_VOIDED,
        ticket=ticket,
        metadata={
            "void_reason": cleaned_reason,
            "deactivated_measurements": deactivated,
            "invalidated_quality_decisions": invalidated_quality_decisions,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "weighbridge_ticket.void", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = WeighbridgeTicketRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        raise
    return ticket
