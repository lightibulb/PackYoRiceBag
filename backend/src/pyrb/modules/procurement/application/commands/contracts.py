"""Procurement contract command handlers (P3.1).

One handler = one transaction (P0.1 rule 22). Handlers own the only commit;
repositories never commit. Audit is staged in the same transaction; repeated
state transitions are idempotent no-ops with no duplicate audit event.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.allocation import (
    allocated_by_contract_line,
)
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    ContractInUseByReceiptsError,
    ContractInUseError,
    ContractLineNotFoundError,
    ContractNotFoundError,
    DuplicateReferenceError,
    IdempotencyConflictError,
    InvalidTransitionError,
    ProcurementInvalidError,
)
from pyrb.modules.procurement.domain.rules import (
    CONTRACT_STATUS_APPROVED,
    CONTRACT_STATUS_CANCELLED,
    CONTRACT_STATUS_CLOSED,
    CONTRACT_STATUS_DRAFT,
    CONTRACT_STATUS_PENDING_APPROVAL,
    CONTRACT_TRANSITIONS,
    assert_allocation_available,
    assert_contract_amendable,
    assert_transition,
    normalize_currency,
    validate_date_order,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    ContractRevision,
    IdempotencyRecord,
)
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
    ContractRevisionRepository,
    DocumentSequenceRepository,
    IdempotencyRepository,
    PurchaseOrderLineRepository,
    lock_contract_allocation,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_CONTRACT_AMENDED,
    PROCUREMENT_CONTRACT_APPROVED,
    PROCUREMENT_CONTRACT_CANCELLED,
    PROCUREMENT_CONTRACT_CLOSED,
    PROCUREMENT_CONTRACT_CREATED,
    PROCUREMENT_CONTRACT_SUBMITTED,
    PROCUREMENT_CONTRACT_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_DUPLICATE_CONSTRAINTS = frozenset({"uq_contract_org_external_ref", "uq_contract_org_number"})
_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"


def _contract_resource(contract_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_contract", id=str(contract_id))


def _audit_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    contract: Contract,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "contract_number": contract.contract_number,
        "status": contract.status,
        "revision": contract.revision,
        "branch_id": str(contract.branch_id),
    }
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=contract.organization_id,
            resource=_contract_resource(contract.id),
            metadata=payload,
        )
    )


def _raise_for_integrity(exc: IntegrityError) -> None:
    name = integrity_constraint_name(exc)
    if name in _DUPLICATE_CONSTRAINTS:
        raise DuplicateReferenceError() from exc
    raise exc


def _normalize_idempotency_key(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 128:
        raise ProcurementInvalidError("Idempotency-Key must be 1-128 characters.")
    return cleaned


def handle_create_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID,
    supplier_party_id: uuid.UUID,
    contract_date: date,
    effective_date: date,
    expiry_date: date,
    currency: str,
    external_ref: str | None = None,
    notes: str | None = None,
    delivery_terms: str | None = None,
    payment_terms: str | None = None,
    commercial_terms: str | None = None,
    idempotency_key: str | None = None,
) -> Contract:
    if not context.has(perms.CONTRACTS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    common.validate_branch(session, org_id, branch_id)
    common.validate_supplier(session, org_id, supplier_party_id)
    validate_date_order(
        effective_date,
        expiry_date,
        start_field="effective_date",
        end_field="expiry_date",
    )
    cleaned_currency = normalize_currency(currency)
    cleaned_external = common.normalize_external_ref(external_ref)
    cleaned_notes = common.normalize_terms(notes, "notes")
    cleaned_delivery = common.normalize_terms(delivery_terms, "delivery_terms")
    cleaned_payment = common.normalize_terms(payment_terms, "payment_terms")
    cleaned_commercial = common.normalize_terms(commercial_terms, "commercial_terms")
    key = _normalize_idempotency_key(idempotency_key)
    payload = {
        "branch_id": branch_id,
        "supplier_party_id": supplier_party_id,
        "contract_date": contract_date,
        "effective_date": effective_date,
        "expiry_date": expiry_date,
        "currency": cleaned_currency,
        "external_ref": cleaned_external,
        "notes": cleaned_notes,
        "delivery_terms": cleaned_delivery,
        "payment_terms": cleaned_payment,
        "commercial_terms": cleaned_commercial,
    }
    digest = common.request_hash(payload)
    if key is not None:
        existing = IdempotencyRepository(session).find(org_id, "contract.create", key)
        if existing is not None:
            if existing.request_hash != digest:
                raise IdempotencyConflictError()
            row = ContractRepository(session).get_in_org(existing.resource_id, org_id)
            if row is None:
                raise IdempotencyConflictError()
            return row
    period_key = str(contract_date.year)
    sequence = DocumentSequenceRepository(session).next_number(org_id, "contract", period_key)
    contract = Contract(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        contract_number=common.document_number("contract", period_key, sequence),
        supplier_party_id=supplier_party_id,
        contract_date=contract_date,
        effective_date=effective_date,
        expiry_date=expiry_date,
        currency=cleaned_currency,
        status=CONTRACT_STATUS_DRAFT,
        external_ref=cleaned_external,
        notes=cleaned_notes,
        delivery_terms=cleaned_delivery,
        payment_terms=cleaned_payment,
        commercial_terms=cleaned_commercial,
        revision=1,
        version=0,
        total_amount=Decimal("0.00"),
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    ContractRepository(session).add(contract)
    if key is not None:
        IdempotencyRepository(session).add(
            IdempotencyRecord(
                id=uuid7(),
                organization_id=org_id,
                operation="contract.create",
                idempotency_key=key,
                request_hash=digest,
                resource_id=contract.id,
            )
        )
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_CREATED,
        contract=contract,
        metadata={"supplier_party_id": str(supplier_party_id), "currency": cleaned_currency},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "contract.create", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = ContractRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        _raise_for_integrity(exc)
    return contract


def _locked_contract(
    session: SASession, context: AuthorizationContext, contract_id: uuid.UUID
) -> Contract:
    contract = ContractRepository(session).get_for_update(contract_id, context.org_id)
    if contract is None:
        raise ContractNotFoundError()
    return contract


def handle_update_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> Contract:
    if not context.has(perms.CONTRACTS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    allowed = {
        "branch_id",
        "supplier_party_id",
        "contract_date",
        "effective_date",
        "expiry_date",
        "currency",
        "external_ref",
        "notes",
        "delivery_terms",
        "payment_terms",
        "commercial_terms",
    }
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    contract = _locked_contract(session, context, contract_id)
    common.check_expected_version(contract.version, expected_version)
    if contract.status != CONTRACT_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft contracts can be edited directly.")
    for required_field in (
        "branch_id",
        "supplier_party_id",
        "contract_date",
        "effective_date",
        "expiry_date",
        "currency",
    ):
        if required_field in changes and changes[required_field] is None:
            raise ProcurementInvalidError(f"{required_field} cannot be null.")
    changed: list[str] = []
    if "branch_id" in changes and changes["branch_id"] != contract.branch_id:
        common.validate_branch(session, org_id, changes["branch_id"])
        contract.branch_id = changes["branch_id"]
        changed.append("branch_id")
    if (
        "supplier_party_id" in changes
        and changes["supplier_party_id"] != contract.supplier_party_id
    ):
        common.validate_supplier(session, org_id, changes["supplier_party_id"])
        contract.supplier_party_id = changes["supplier_party_id"]
        changed.append("supplier_party_id")
    new_contract_date = changes.get("contract_date", contract.contract_date)
    if new_contract_date != contract.contract_date:
        contract.contract_date = new_contract_date
        changed.append("contract_date")
    new_effective = changes.get("effective_date", contract.effective_date)
    new_expiry = changes.get("expiry_date", contract.expiry_date)
    validate_date_order(
        new_effective,
        new_expiry,
        start_field="effective_date",
        end_field="expiry_date",
    )
    if new_effective != contract.effective_date:
        contract.effective_date = new_effective
        changed.append("effective_date")
    if new_expiry != contract.expiry_date:
        contract.expiry_date = new_expiry
        changed.append("expiry_date")
    if "currency" in changes:
        cleaned_currency = normalize_currency(changes["currency"])
        if cleaned_currency != contract.currency:
            contract.currency = cleaned_currency
            changed.append("currency")
    if "external_ref" in changes:
        cleaned = common.normalize_external_ref(changes["external_ref"])
        if cleaned != contract.external_ref:
            contract.external_ref = cleaned
            changed.append("external_ref")
    for field in ("notes", "delivery_terms", "payment_terms", "commercial_terms"):
        if field in changes:
            cleaned = common.normalize_terms(changes[field], field)
            if cleaned != getattr(contract, field):
                setattr(contract, field, cleaned)
                changed.append(field)
    if not changed:
        return contract
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_UPDATED,
        contract=contract,
        metadata={"changed_fields": sorted(changed)},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract


def _validated_line_fields(
    session: SASession,
    org_id: uuid.UUID,
    *,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
    quantity: Any,
    unit_id: uuid.UUID,
    price_basis_quantity: Any,
    price_basis_unit_id: uuid.UUID,
    unit_price: Any,
    quantity_tolerance_percent: Any,
    delivery_window_start_date: date | None,
    delivery_window_end_date: date | None,
    commercial_notes: Any,
) -> dict[str, Any]:
    common.validate_product(session, org_id, product_id, product_variant_id)
    common.validate_line_dates(delivery_window_start_date, delivery_window_end_date)
    tolerance = common.validate_tolerance(quantity_tolerance_percent)
    calc = common.prepare_line_calculation(
        session,
        org_id,
        quantity=quantity,
        unit_id=unit_id,
        price_basis_quantity=price_basis_quantity,
        price_basis_unit_id=price_basis_unit_id,
        unit_price=unit_price,
    )
    notes = common.normalize_terms(commercial_notes, "commercial_notes")
    return {
        **calc,
        "product_id": product_id,
        "product_variant_id": product_variant_id,
        "unit_id": unit_id,
        "price_basis_unit_id": price_basis_unit_id,
        "quantity_tolerance_percent": tolerance,
        "delivery_window_start_date": delivery_window_start_date,
        "delivery_window_end_date": delivery_window_end_date,
        "commercial_notes": notes,
    }


def handle_add_contract_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    product_id: uuid.UUID,
    contracted_quantity: Any,
    unit_id: uuid.UUID,
    price_basis_quantity: Any,
    price_basis_unit_id: uuid.UUID,
    unit_price: Any,
    product_variant_id: uuid.UUID | None = None,
    quantity_tolerance_percent: Any = None,
    delivery_window_start_date: date | None = None,
    delivery_window_end_date: date | None = None,
    commercial_notes: str | None = None,
    expected_version: int | None = None,
) -> ContractLine:
    if not context.has(perms.CONTRACTS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    contract = _locked_contract(session, context, contract_id)
    common.check_expected_version(contract.version, expected_version)
    if contract.status != CONTRACT_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft contract lines can be edited.")
    fields = _validated_line_fields(
        session,
        org_id,
        product_id=product_id,
        product_variant_id=product_variant_id,
        quantity=contracted_quantity,
        unit_id=unit_id,
        price_basis_quantity=price_basis_quantity,
        price_basis_unit_id=price_basis_unit_id,
        unit_price=unit_price,
        quantity_tolerance_percent=quantity_tolerance_percent,
        delivery_window_start_date=delivery_window_start_date,
        delivery_window_end_date=delivery_window_end_date,
        commercial_notes=commercial_notes,
    )
    repo = ContractLineRepository(session)
    line = ContractLine(
        id=uuid7(),
        organization_id=org_id,
        contract_id=contract.id,
        line_number=repo.next_line_number(contract.id),
        contracted_quantity=fields["quantity"],
        unit_code_snapshot=fields["unit_code_snapshot"],
        unit_factor_snapshot=fields["unit_factor_snapshot"],
        price_basis_quantity=fields["price_basis_quantity"],
        price_basis_unit_code_snapshot=fields["price_basis_unit_code_snapshot"],
        price_basis_unit_factor_snapshot=fields["price_basis_unit_factor_snapshot"],
        dimension_code=fields["dimension_code"],
        unit_price=fields["unit_price"],
        line_amount=fields["line_amount"],
        calculation_trace=fields["calculation_trace"],
        product_id=fields["product_id"],
        product_variant_id=fields["product_variant_id"],
        unit_id=fields["unit_id"],
        price_basis_unit_id=fields["price_basis_unit_id"],
        quantity_tolerance_percent=fields["quantity_tolerance_percent"],
        delivery_window_start_date=fields["delivery_window_start_date"],
        delivery_window_end_date=fields["delivery_window_end_date"],
        commercial_notes=fields["commercial_notes"],
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(line)
    session.flush()
    common.recompute_contract_total(session, contract, org_id)
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_UPDATED,
        contract=contract,
        metadata={
            "changed_fields": ["lines"],
            "added_line_number": line.line_number,
            "line_amount": format(Decimal(line.line_amount), "f"),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return line


def handle_update_contract_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    line_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> ContractLine:
    if not context.has(perms.CONTRACTS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    allowed = {
        "product_id",
        "product_variant_id",
        "contracted_quantity",
        "unit_id",
        "price_basis_quantity",
        "price_basis_unit_id",
        "unit_price",
        "quantity_tolerance_percent",
        "delivery_window_start_date",
        "delivery_window_end_date",
        "commercial_notes",
    }
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    contract = _locked_contract(session, context, contract_id)
    common.check_expected_version(contract.version, expected_version)
    if contract.status != CONTRACT_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft contract lines can be edited.")
    repo = ContractLineRepository(session)
    line = repo.get_for_update(line_id, contract_id, org_id)
    if line is None:
        raise ContractLineNotFoundError()
    fields = _validated_line_fields(
        session,
        org_id,
        product_id=changes.get("product_id", line.product_id),
        product_variant_id=changes.get("product_variant_id", line.product_variant_id),
        quantity=changes.get("contracted_quantity", line.contracted_quantity),
        unit_id=changes.get("unit_id", line.unit_id),
        price_basis_quantity=changes.get("price_basis_quantity", line.price_basis_quantity),
        price_basis_unit_id=changes.get("price_basis_unit_id", line.price_basis_unit_id),
        unit_price=changes.get("unit_price", line.unit_price),
        quantity_tolerance_percent=changes.get(
            "quantity_tolerance_percent", line.quantity_tolerance_percent
        ),
        delivery_window_start_date=changes.get(
            "delivery_window_start_date", line.delivery_window_start_date
        ),
        delivery_window_end_date=changes.get(
            "delivery_window_end_date", line.delivery_window_end_date
        ),
        commercial_notes=changes.get("commercial_notes", line.commercial_notes),
    )
    line.product_id = fields["product_id"]
    line.product_variant_id = fields["product_variant_id"]
    line.contracted_quantity = fields["quantity"]
    line.unit_id = fields["unit_id"]
    line.unit_code_snapshot = fields["unit_code_snapshot"]
    line.unit_factor_snapshot = fields["unit_factor_snapshot"]
    line.price_basis_quantity = fields["price_basis_quantity"]
    line.price_basis_unit_id = fields["price_basis_unit_id"]
    line.price_basis_unit_code_snapshot = fields["price_basis_unit_code_snapshot"]
    line.price_basis_unit_factor_snapshot = fields["price_basis_unit_factor_snapshot"]
    line.dimension_code = fields["dimension_code"]
    line.unit_price = fields["unit_price"]
    line.line_amount = fields["line_amount"]
    line.calculation_trace = fields["calculation_trace"]
    line.quantity_tolerance_percent = fields["quantity_tolerance_percent"]
    line.delivery_window_start_date = fields["delivery_window_start_date"]
    line.delivery_window_end_date = fields["delivery_window_end_date"]
    line.commercial_notes = fields["commercial_notes"]
    line.updated_by_id = context.user_id
    session.flush()
    common.recompute_contract_total(session, contract, org_id)
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_UPDATED,
        contract=contract,
        metadata={
            "changed_fields": ["lines"],
            "updated_line_number": line.line_number,
            "line_amount": format(Decimal(line.line_amount), "f"),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return line


def handle_delete_contract_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    line_id: uuid.UUID,
    expected_version: int | None = None,
) -> None:
    if not context.has(perms.CONTRACTS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    contract = _locked_contract(session, context, contract_id)
    common.check_expected_version(contract.version, expected_version)
    if contract.status != CONTRACT_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft contract lines can be deleted.")
    repo = ContractLineRepository(session)
    line = repo.get_for_update(line_id, contract_id, org_id)
    if line is None:
        raise ContractLineNotFoundError()
    line_number = line.line_number
    repo.delete(line)
    session.flush()
    common.recompute_contract_total(session, contract, org_id)
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_UPDATED,
        contract=contract,
        metadata={"changed_fields": ["lines"], "deleted_line_number": line_number},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)


def _validate_contract_for_approval(
    session: SASession,
    contract: Contract,
) -> list[ContractLine]:
    org_id = contract.organization_id
    common.validate_branch(session, org_id, contract.branch_id)
    common.validate_supplier(session, org_id, contract.supplier_party_id)
    lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
    common.require_non_empty_lines(bool(lines), "Contract")
    for line in lines:
        common.validate_product(session, org_id, line.product_id, line.product_variant_id)
        _, unit_factor, _ = common.unit_snapshot(session, org_id, line.unit_id)
        _, basis_factor, _ = common.unit_snapshot(session, org_id, line.price_basis_unit_id)
        if unit_factor != Decimal(line.unit_factor_snapshot):
            raise ProcurementInvalidError(
                "Referenced unit definition changed; amend the draft line."
            )
        if basis_factor != Decimal(line.price_basis_unit_factor_snapshot):
            raise ProcurementInvalidError(
                "Referenced unit definition changed; amend the draft line."
            )
    return lines


def handle_submit_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
) -> Contract:
    if not context.has(perms.CONTRACTS_SUBMIT):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    contract = _locked_contract(session, context, contract_id)
    if contract.status == CONTRACT_STATUS_PENDING_APPROVAL:
        return contract
    assert_transition(contract.status, CONTRACT_STATUS_PENDING_APPROVAL, CONTRACT_TRANSITIONS)
    _validate_contract_for_approval(session, contract)
    now = datetime.now(UTC)
    contract.status = CONTRACT_STATUS_PENDING_APPROVAL
    contract.submitted_at = now
    contract.submitted_by_id = context.user_id
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_SUBMITTED,
        contract=contract,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract


def handle_approve_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
) -> Contract:
    if not context.has(perms.CONTRACTS_APPROVE):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    contract = _locked_contract(session, context, contract_id)
    if contract.status == CONTRACT_STATUS_APPROVED:
        return contract
    assert_transition(contract.status, CONTRACT_STATUS_APPROVED, CONTRACT_TRANSITIONS)
    lines = _validate_contract_for_approval(session, contract)
    now = datetime.now(UTC)
    contract.status = CONTRACT_STATUS_APPROVED
    contract.approved_at = now
    contract.approved_by_id = context.user_id
    contract.updated_by_id = context.user_id
    contract.version += 1
    contract.revision = 1
    ContractRevisionRepository(session).add(
        ContractRevision(
            id=uuid7(),
            organization_id=contract.organization_id,
            contract_id=contract.id,
            revision_no=1,
            snapshot=common.contract_snapshot(contract, lines),
            reason=None,
            created_by_id=context.user_id,
        )
    )
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_APPROVED,
        contract=contract,
        metadata={"approved_by_id": str(context.user_id)},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract


def handle_amend_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    reason: str,
    changes: dict[str, Any],
    line_changes: list[dict[str, Any]] | None = None,
    expected_version: int | None = None,
) -> Contract:
    if not context.has(perms.CONTRACTS_AMEND):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    cleaned_reason = common.normalize_required_reason(reason)
    allowed = {
        "effective_date",
        "expiry_date",
        "notes",
        "delivery_terms",
        "payment_terms",
        "commercial_terms",
    }
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Header fields not amendable: {sorted(unknown)}")
    lock_contract_allocation(session, contract_id)
    contract = _locked_contract(session, context, contract_id)
    common.check_expected_version(contract.version, expected_version)
    assert_contract_amendable(contract.status)
    for required_field in ("effective_date", "expiry_date"):
        if required_field in changes and changes[required_field] is None:
            raise ProcurementInvalidError(f"{required_field} cannot be null.")
    changed: list[str] = []
    new_effective = changes.get("effective_date", contract.effective_date)
    new_expiry = changes.get("expiry_date", contract.expiry_date)
    validate_date_order(
        new_effective,
        new_expiry,
        start_field="effective_date",
        end_field="expiry_date",
    )
    if new_effective != contract.effective_date:
        contract.effective_date = new_effective
        changed.append("effective_date")
    if new_expiry != contract.expiry_date:
        contract.expiry_date = new_expiry
        changed.append("expiry_date")
    for field in ("notes", "delivery_terms", "payment_terms", "commercial_terms"):
        if field in changes:
            cleaned = common.normalize_terms(changes[field], field)
            if cleaned != getattr(contract, field):
                setattr(contract, field, cleaned)
                changed.append(field)
    lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
    by_id = {line.id: line for line in lines}
    changed_lines: list[int] = []
    if line_changes:
        allowed_line = {
            "line_id",
            "contracted_quantity",
            "unit_price",
            "price_basis_quantity",
            "quantity_tolerance_percent",
            "delivery_window_start_date",
            "delivery_window_end_date",
            "commercial_notes",
        }
        for item in line_changes:
            unknown_line = set(item) - allowed_line
            if unknown_line:
                raise ProcurementInvalidError(f"Line fields not amendable: {sorted(unknown_line)}")
            line_id = item.get("line_id")
            if not isinstance(line_id, uuid.UUID) or line_id not in by_id:
                raise ContractLineNotFoundError()
            line = by_id[line_id]
            fields = _validated_line_fields(
                session,
                org_id,
                product_id=line.product_id,
                product_variant_id=line.product_variant_id,
                quantity=item.get("contracted_quantity", line.contracted_quantity),
                unit_id=line.unit_id,
                price_basis_quantity=item.get("price_basis_quantity", line.price_basis_quantity),
                price_basis_unit_id=line.price_basis_unit_id,
                unit_price=item.get("unit_price", line.unit_price),
                quantity_tolerance_percent=item.get(
                    "quantity_tolerance_percent", line.quantity_tolerance_percent
                ),
                delivery_window_start_date=item.get(
                    "delivery_window_start_date", line.delivery_window_start_date
                ),
                delivery_window_end_date=item.get(
                    "delivery_window_end_date", line.delivery_window_end_date
                ),
                commercial_notes=item.get("commercial_notes", line.commercial_notes),
            )
            line.contracted_quantity = fields["quantity"]
            line.price_basis_quantity = fields["price_basis_quantity"]
            line.unit_price = fields["unit_price"]
            line.line_amount = fields["line_amount"]
            line.calculation_trace = fields["calculation_trace"]
            line.quantity_tolerance_percent = fields["quantity_tolerance_percent"]
            line.delivery_window_start_date = fields["delivery_window_start_date"]
            line.delivery_window_end_date = fields["delivery_window_end_date"]
            line.commercial_notes = fields["commercial_notes"]
            line.updated_by_id = context.user_id
            changed_lines.append(line.line_number)
    if not changed and not changed_lines:
        raise ProcurementInvalidError("An amendment must change at least one field or line.")
    session.flush()
    allocated = allocated_by_contract_line(session, org_id, contract.id, lines)
    for line in lines:
        # Reductions below already consumed allocation are rejected; existing
        # purchase orders are never silently altered.
        assert_allocation_available(
            Decimal(line.contracted_quantity),
            None
            if line.quantity_tolerance_percent is None
            else Decimal(line.quantity_tolerance_percent),
            allocated.get(line.id, Decimal("0")),
            Decimal("0"),
        )
    common.recompute_contract_total(session, contract, org_id)
    contract.revision += 1
    contract.version += 1
    contract.updated_by_id = context.user_id
    ContractRevisionRepository(session).add(
        ContractRevision(
            id=uuid7(),
            organization_id=org_id,
            contract_id=contract.id,
            revision_no=contract.revision,
            snapshot=common.contract_snapshot(contract, lines),
            reason=cleaned_reason,
            created_by_id=context.user_id,
        )
    )
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_AMENDED,
        contract=contract,
        metadata={
            "reason": cleaned_reason,
            "changed_fields": sorted(changed),
            "changed_line_numbers": sorted(changed_lines),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract


def handle_cancel_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    reason: str | None = None,
) -> Contract:
    if not context.has(perms.CONTRACTS_CANCEL):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    lock_contract_allocation(session, contract_id)
    contract = _locked_contract(session, context, contract_id)
    if contract.status == CONTRACT_STATUS_CANCELLED:
        return contract
    if contract.status == CONTRACT_STATUS_CLOSED:
        raise InvalidTransitionError()
    if contract.status == CONTRACT_STATUS_APPROVED:
        consuming = PurchaseOrderLineRepository(session).consuming_for_contract(
            contract.organization_id, contract.id
        )
        if consuming:
            raise ContractInUseError()
    if PurchaseReceiptRepository(session).has_posted_for_contract(
        contract.organization_id, contract.id
    ):
        raise ContractInUseByReceiptsError()
    assert_transition(contract.status, CONTRACT_STATUS_CANCELLED, CONTRACT_TRANSITIONS)
    cleaned_reason = common.normalize_reason(reason, "reason")
    contract.status = CONTRACT_STATUS_CANCELLED
    contract.cancelled_at = datetime.now(UTC)
    contract.cancelled_by_id = context.user_id
    contract.cancel_reason = cleaned_reason
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_CANCELLED,
        contract=contract,
        metadata={"reason": cleaned_reason},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract


def handle_close_contract(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    reason: str | None = None,
) -> Contract:
    if not context.has(perms.CONTRACTS_CLOSE):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    lock_contract_allocation(session, contract_id)
    contract = _locked_contract(session, context, contract_id)
    if contract.status == CONTRACT_STATUS_CLOSED:
        return contract
    assert_transition(contract.status, CONTRACT_STATUS_CLOSED, CONTRACT_TRANSITIONS)
    cleaned_reason = common.normalize_reason(reason, "reason")
    contract.status = CONTRACT_STATUS_CLOSED
    contract.closed_at = datetime.now(UTC)
    contract.closed_by_id = context.user_id
    contract.close_reason = cleaned_reason
    contract.updated_by_id = context.user_id
    contract.version += 1
    _audit_contract(
        session,
        context,
        action=PROCUREMENT_CONTRACT_CLOSED,
        contract=contract,
        metadata={"reason": cleaned_reason},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return contract
