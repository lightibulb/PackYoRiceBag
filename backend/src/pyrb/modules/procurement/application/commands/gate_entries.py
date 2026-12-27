"""Gate-entry command handlers (P3.2).

One handler = one transaction. Gate entry rows are locked FOR UPDATE before any
lifecycle mutation; procurement references are validated for organization,
branch, supplier, product, and commitment eligibility at registration/update
time. Historical associations survive later commitment cancellation.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    ActiveTicketConflictError,
    IdempotencyConflictError,
    InvalidTransitionError,
    ProcurementInvalidError,
    VehicleVisitConflictError,
)
from pyrb.modules.procurement.domain.rules import (
    normalize_optional_text,
    normalize_required_text,
)
from pyrb.modules.procurement.domain.weighbridge_rules import (
    GATE_ENTRY_STATUS_CANCELLED,
    GATE_ENTRY_STATUS_DEPARTED,
    GATE_ENTRY_STATUS_REGISTERED,
    GATE_ENTRY_TRANSITIONS,
    assert_transition,
    normalize_optional_vehicle_registration,
    normalize_vehicle_registration,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    DocumentSequenceRepository,
    GateEntryRepository,
    IdempotencyRepository,
    WeighbridgeTicketRepository,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import GateEntry
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_GATE_ENTRY_ARRIVED,
    PROCUREMENT_GATE_ENTRY_CANCELLED,
    PROCUREMENT_GATE_ENTRY_DEPARTED,
    PROCUREMENT_GATE_ENTRY_REGISTERED,
    PROCUREMENT_GATE_ENTRY_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_ACTIVE_VEHICLE_INDEX = "uq_gate_entry_active_vehicle"
_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"
_REFERENCE_FIELDS = (
    "supplier_party_id",
    "contract_id",
    "purchase_order_id",
    "purchase_order_line_id",
    "expected_product_id",
    "expected_product_variant_id",
)
_IDENTITY_FIELDS = (
    "vehicle_registration",
    "vehicle_type",
    "trailer_registration",
    "transporter_party_id",
    *_REFERENCE_FIELDS,
)
_DESCRIPTIVE_FIELDS = ("entry_purpose", "remarks")


def _resource(gate_entry_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_gate_entry", id=str(gate_entry_id))


def _audit_gate(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    gate: GateEntry,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "gate_entry_number": gate.gate_entry_number,
        "status": gate.status,
        "branch_id": str(gate.branch_id),
        "vehicle_registration_normalized": gate.vehicle_registration_normalized,
    }
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=gate.organization_id,
            branch_id=gate.branch_id,
            resource=_resource(gate.id),
            metadata=payload,
        )
    )


def _locked_gate(
    session: SASession, context: AuthorizationContext, gate_entry_id: uuid.UUID
) -> GateEntry:
    gate = GateEntryRepository(session).get_for_update(gate_entry_id, context.org_id)
    if gate is None:
        from pyrb.modules.procurement.domain.errors import GateEntryNotFoundError

        raise GateEntryNotFoundError()
    return gate


def _reference_metadata(gate: GateEntry) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    for field in (
        "supplier_party_id",
        "transporter_party_id",
        "contract_id",
        "purchase_order_id",
        "purchase_order_line_id",
        "expected_product_id",
        "expected_product_variant_id",
    ):
        value = getattr(gate, field)
        if value is not None:
            metadata[field] = str(value)
    return metadata


def handle_register_gate_entry(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID,
    vehicle_registration: str,
    vehicle_type: str | None = None,
    trailer_registration: str | None = None,
    transporter_party_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    purchase_order_line_id: uuid.UUID | None = None,
    expected_product_id: uuid.UUID | None = None,
    expected_product_variant_id: uuid.UUID | None = None,
    entry_purpose: str | None = None,
    remarks: str | None = None,
    idempotency_key: str | None = None,
) -> GateEntry:
    if not context.has(perms.GATE_ENTRIES_REGISTER):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    display, normalized = normalize_vehicle_registration(vehicle_registration)
    trailer_display, trailer_normalized = normalize_optional_vehicle_registration(
        trailer_registration
    )
    cleaned_vehicle_type = normalize_optional_text(
        vehicle_type, field="vehicle_type", max_length=32
    )
    cleaned_purpose = normalize_optional_text(entry_purpose, field="entry_purpose", max_length=64)
    cleaned_remarks = normalize_optional_text(remarks, field="remarks", max_length=2000)
    key = common.normalize_idempotency_key(idempotency_key)
    payload = {
        "branch_id": str(branch_id),
        "vehicle_registration_display": display,
        "vehicle_registration_normalized": normalized,
        "vehicle_type": cleaned_vehicle_type,
        "trailer_registration": trailer_display,
        "trailer_registration_normalized": trailer_normalized,
        "transporter_party_id": None if transporter_party_id is None else str(transporter_party_id),
        "supplier_party_id": None if supplier_party_id is None else str(supplier_party_id),
        "contract_id": None if contract_id is None else str(contract_id),
        "purchase_order_id": None if purchase_order_id is None else str(purchase_order_id),
        "purchase_order_line_id": None
        if purchase_order_line_id is None
        else str(purchase_order_line_id),
        "expected_product_id": None if expected_product_id is None else str(expected_product_id),
        "expected_product_variant_id": None
        if expected_product_variant_id is None
        else str(expected_product_variant_id),
        "entry_purpose": cleaned_purpose,
        "remarks": cleaned_remarks,
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "gate_entry.register", key, digest)
    if existing is not None:
        row = GateEntryRepository(session).get_in_org(existing.resource_id, org_id)
        if row is None:
            raise IdempotencyConflictError()
        return row
    common.validate_branch(session, org_id, branch_id)
    if transporter_party_id is not None:
        common.validate_transporter(session, org_id, transporter_party_id)
    refs = common.resolve_procurement_references(
        session,
        org_id,
        branch_id,
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        purchase_order_line_id=purchase_order_line_id,
        expected_product_id=expected_product_id,
        expected_product_variant_id=expected_product_variant_id,
    )
    gate_repo = GateEntryRepository(session)
    duplicate = gate_repo.active_for_vehicle(org_id, branch_id, normalized)
    if duplicate is not None:
        raise VehicleVisitConflictError()
    period_key = str(datetime.now(UTC).year)
    sequence = DocumentSequenceRepository(session).next_number(org_id, "gate_entry", period_key)
    gate = GateEntry(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        gate_entry_number=common.document_number("gate_entry", period_key, sequence),
        vehicle_registration_display=display,
        vehicle_registration_normalized=normalized,
        vehicle_type=cleaned_vehicle_type,
        trailer_registration=trailer_display,
        trailer_registration_normalized=trailer_normalized,
        transporter_party_id=transporter_party_id,
        supplier_party_id=refs["supplier_party_id"],
        contract_id=refs["contract_id"],
        purchase_order_id=refs["purchase_order_id"],
        purchase_order_line_id=refs["purchase_order_line_id"],
        expected_product_id=refs["expected_product_id"],
        expected_product_variant_id=refs["expected_product_variant_id"],
        entry_purpose=cleaned_purpose,
        remarks=cleaned_remarks,
        status=GATE_ENTRY_STATUS_REGISTERED,
        arrival_at=datetime.now(UTC),
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    gate_repo.add(gate)
    common.idempotency_stage(session, org_id, "gate_entry.register", key, digest, gate.id)
    _audit_gate(
        session,
        context,
        action=PROCUREMENT_GATE_ENTRY_REGISTERED,
        gate=gate,
        metadata={
            "vehicle_type": cleaned_vehicle_type,
            "entry_purpose": cleaned_purpose,
            **_reference_metadata(gate),
        },
    )
    _audit_gate(
        session,
        context,
        action=PROCUREMENT_GATE_ENTRY_ARRIVED,
        gate=gate,
        metadata={
            "arrival_at": gate.arrival_at.isoformat(),
            **_reference_metadata(gate),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            existing = IdempotencyRepository(session).find(org_id, "gate_entry.register", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = GateEntryRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            if name == _IDEMPOTENCY_UQ:
                raise IdempotencyConflictError() from exc
        if name == _ACTIVE_VEHICLE_INDEX:
            raise VehicleVisitConflictError() from exc
        raise
    return gate


def handle_update_gate_entry(
    session: SASession,
    context: AuthorizationContext,
    *,
    gate_entry_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> GateEntry:
    if not context.has(perms.GATE_ENTRIES_REGISTER):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    allowed = set(_IDENTITY_FIELDS) | set(_DESCRIPTIVE_FIELDS)
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    gate = _locked_gate(session, context, gate_entry_id)
    common.check_expected_version(gate.version, expected_version)
    if gate.status in (GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_STATUS_CANCELLED):
        raise InvalidTransitionError("Departed or cancelled gate entries cannot be edited.")
    identity_fields = set(changes) & set(_IDENTITY_FIELDS)
    if WeighbridgeTicketRepository(session).active_for_gate_entry(gate.id, org_id) is not None:
        raise InvalidTransitionError("Gate entry is locked while a ticket is active.")
    if gate.status != GATE_ENTRY_STATUS_REGISTERED and identity_fields:
        raise InvalidTransitionError(
            "Identity and procurement references are locked after weighing starts."
        )

    changed: list[str] = []
    if "vehicle_registration" in changes:
        display, normalized = normalize_vehicle_registration(changes["vehicle_registration"])
        if (
            display != gate.vehicle_registration_display
            or normalized != gate.vehicle_registration_normalized
        ):
            duplicate = GateEntryRepository(session).active_for_vehicle(
                org_id, gate.branch_id, normalized
            )
            if duplicate is not None and duplicate.id != gate.id:
                raise VehicleVisitConflictError()
            gate.vehicle_registration_display = display
            gate.vehicle_registration_normalized = normalized
            changed.append("vehicle_registration")
    if "vehicle_type" in changes:
        cleaned = normalize_optional_text(
            changes["vehicle_type"], field="vehicle_type", max_length=32
        )
        if cleaned != gate.vehicle_type:
            gate.vehicle_type = cleaned
            changed.append("vehicle_type")
    if "trailer_registration" in changes:
        value = changes["trailer_registration"]
        if value is None:
            gate.trailer_registration = None
            gate.trailer_registration_normalized = None
        else:
            display, normalized = normalize_vehicle_registration(
                value, field="trailer_registration"
            )
            gate.trailer_registration = display
            gate.trailer_registration_normalized = normalized
        changed.append("trailer_registration")

    if "transporter_party_id" in changes:
        value = changes["transporter_party_id"]
        if value is not None:
            common.validate_transporter(session, org_id, value)
        if value != gate.transporter_party_id:
            gate.transporter_party_id = value
            changed.append("transporter_party_id")

    if "entry_purpose" in changes:
        cleaned = normalize_optional_text(
            changes["entry_purpose"], field="entry_purpose", max_length=64
        )
        if cleaned != gate.entry_purpose:
            gate.entry_purpose = cleaned
            changed.append("entry_purpose")
    if "remarks" in changes:
        cleaned = normalize_optional_text(changes["remarks"], field="remarks", max_length=2000)
        if cleaned != gate.remarks:
            gate.remarks = cleaned
            changed.append("remarks")

    reference_changed = bool(set(changes) & set(_REFERENCE_FIELDS))
    if reference_changed:
        merged = {
            field: changes[field] if field in changes else getattr(gate, field)
            for field in _REFERENCE_FIELDS
        }
        refs = common.resolve_procurement_references(
            session,
            org_id,
            gate.branch_id,
            supplier_party_id=merged["supplier_party_id"],
            contract_id=merged["contract_id"],
            purchase_order_id=merged["purchase_order_id"],
            purchase_order_line_id=merged["purchase_order_line_id"],
            expected_product_id=merged["expected_product_id"],
            expected_product_variant_id=merged["expected_product_variant_id"],
        )
        for field, value in refs.items():
            if getattr(gate, field) != value:
                setattr(gate, field, value)
                changed.append(field)
        inferred = set(refs) - set(changes)
        for field in inferred:
            if (
                getattr(gate, field) == refs[field]
                and field not in changed
                and merged[field] is None
                and refs[field] is not None
            ):
                # Inference can fill a previously null field (for example PO->contract).
                changed.append(field)

    if not changed:
        return gate
    gate.updated_by_id = context.user_id
    gate.version += 1
    _audit_gate(
        session,
        context,
        action=PROCUREMENT_GATE_ENTRY_UPDATED,
        gate=gate,
        metadata={"changed_fields": sorted(set(changed))},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _ACTIVE_VEHICLE_INDEX:
            raise VehicleVisitConflictError() from exc
        raise
    return gate


def handle_cancel_gate_entry(
    session: SASession,
    context: AuthorizationContext,
    *,
    gate_entry_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
) -> GateEntry:
    if not context.has(perms.GATE_ENTRIES_REGISTER):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    gate = _locked_gate(session, context, gate_entry_id)
    common.check_expected_version(gate.version, expected_version)
    if gate.status == GATE_ENTRY_STATUS_CANCELLED:
        return gate
    if gate.status != GATE_ENTRY_STATUS_REGISTERED:
        raise InvalidTransitionError("Only unweighed registered visits can be cancelled.")
    if WeighbridgeTicketRepository(session).active_for_gate_entry(gate.id, org_id) is not None:
        raise ActiveTicketConflictError()
    cleaned_reason = normalize_required_text(reason, field="cancel_reason", max_length=2000)
    gate.status = GATE_ENTRY_STATUS_CANCELLED
    gate.cancelled_at = datetime.now(UTC)
    gate.cancelled_by_id = context.user_id
    gate.cancel_reason = cleaned_reason
    gate.updated_by_id = context.user_id
    gate.version += 1
    _audit_gate(
        session,
        context,
        action=PROCUREMENT_GATE_ENTRY_CANCELLED,
        gate=gate,
        metadata={"reason": cleaned_reason},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise exc
    return gate


def handle_depart_gate_entry(
    session: SASession,
    context: AuthorizationContext,
    *,
    gate_entry_id: uuid.UUID,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> GateEntry:
    if not context.has(perms.GATE_ENTRIES_DEPART):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {"gate_entry_id": str(gate_entry_id), "expected_version": expected_version}
    )
    existing = common.idempotency_lookup(session, org_id, "gate_entry.depart", key, digest)
    if existing is not None:
        row = GateEntryRepository(session).get_in_org(existing.resource_id, org_id)
        if row is None:
            raise IdempotencyConflictError()
        return row
    gate = _locked_gate(session, context, gate_entry_id)
    if gate.status == GATE_ENTRY_STATUS_DEPARTED:
        if key is not None:
            common.idempotency_stage(session, org_id, "gate_entry.depart", key, digest, gate.id)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                if integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
                    existing = IdempotencyRepository(session).find(org_id, "gate_entry.depart", key)
                    if existing is not None:
                        if existing.request_hash != digest:
                            raise IdempotencyConflictError() from exc
                        row = GateEntryRepository(session).get_in_org(existing.resource_id, org_id)
                        if row is not None:
                            return row
                    raise IdempotencyConflictError() from exc
                raise
        return gate
    common.check_expected_version(gate.version, expected_version)
    assert_transition(gate.status, GATE_ENTRY_STATUS_DEPARTED, GATE_ENTRY_TRANSITIONS)
    now = datetime.now(UTC)
    gate.status = GATE_ENTRY_STATUS_DEPARTED
    gate.departure_at = now
    gate.departed_by_id = context.user_id
    gate.updated_by_id = context.user_id
    gate.version += 1
    common.idempotency_stage(session, org_id, "gate_entry.depart", key, digest, gate.id)
    _audit_gate(
        session,
        context,
        action=PROCUREMENT_GATE_ENTRY_DEPARTED,
        gate=gate,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "gate_entry.depart", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = GateEntryRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        raise
    return gate
