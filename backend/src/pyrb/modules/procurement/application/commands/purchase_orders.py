"""Purchase order command handlers (P3.1).

One handler = one transaction (P0.1 rule 22). Contract allocation is consumed
only by `approved`/`issued` orders and is computed live under a contract-scoped
advisory transaction lock plus contract row FOR UPDATE; no mutable counter can
diverge. Cancellation releases allocation by changing status.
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
from pyrb.modules.procurement.application.allocation import allocated_by_contract_line
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    ContractExpiredError,
    ContractLineNotFoundError,
    ContractNotFoundError,
    DuplicateReferenceError,
    IdempotencyConflictError,
    InvalidTransitionError,
    ProcurementInvalidError,
    PurchaseOrderInUseError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderNotFoundError,
    UnitIncompatibleError,
)
from pyrb.modules.procurement.domain.rules import (
    CONTRACT_STATUS_APPROVED,
    PO_STATUS_APPROVED,
    PO_STATUS_CANCELLED,
    PO_STATUS_DRAFT,
    PO_STATUS_ISSUED,
    PO_STATUS_PENDING_APPROVAL,
    PO_TRANSITIONS,
    assert_allocation_available,
    assert_transition,
    convert_snapshot_quantity,
    normalize_currency,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    IdempotencyRecord,
    PurchaseOrder,
    PurchaseOrderLine,
)
from pyrb.modules.procurement.infrastructure.receipt_repositories import (
    PurchaseReceiptRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
    DocumentSequenceRepository,
    IdempotencyRepository,
    PurchaseOrderLineRepository,
    PurchaseOrderRepository,
    lock_contract_allocation,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_ALLOCATION_CHANGED,
    PROCUREMENT_PURCHASE_ORDER_APPROVED,
    PROCUREMENT_PURCHASE_ORDER_CANCELLED,
    PROCUREMENT_PURCHASE_ORDER_CREATED,
    PROCUREMENT_PURCHASE_ORDER_ISSUED,
    PROCUREMENT_PURCHASE_ORDER_SUBMITTED,
    PROCUREMENT_PURCHASE_ORDER_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_DUPLICATE_CONSTRAINTS = frozenset(
    {"uq_purchase_order_org_external_ref", "uq_purchase_order_org_number"}
)
_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"


def _po_resource(po_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_purchase_order", id=str(po_id))


def _contract_resource(contract_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_contract", id=str(contract_id))


def _audit_po(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    po: PurchaseOrder,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "order_number": po.order_number,
        "status": po.status,
        "branch_id": str(po.branch_id),
    }
    if po.contract_id is not None:
        payload["contract_id"] = str(po.contract_id)
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=po.organization_id,
            resource=_po_resource(po.id),
            metadata=payload,
        )
    )


def _audit_allocation_changed(
    session: SASession,
    context: AuthorizationContext,
    *,
    contract_id: uuid.UUID,
    po_id: uuid.UUID,
    action_detail: str,
) -> None:
    AuditRecorder(session).record(
        user_action_spec(
            action=PROCUREMENT_ALLOCATION_CHANGED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_contract_resource(contract_id),
            metadata={
                "contract_id": str(contract_id),
                "purchase_order_id": str(po_id),
                "change": action_detail,
            },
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


def _get_contract(
    session: SASession,
    org_id: uuid.UUID,
    contract_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Contract:
    repo = ContractRepository(session)
    contract = (
        repo.get_for_update(contract_id, org_id)
        if for_update
        else repo.get_in_org(contract_id, org_id)
    )
    if contract is None:
        raise ContractNotFoundError()
    return contract


def _validate_contract_link(
    session: SASession,
    org_id: uuid.UUID,
    *,
    contract_id: uuid.UUID | None,
    supplier_party_id: uuid.UUID,
    branch_id: uuid.UUID,
    currency: str,
    order_date: date,
    require_available: bool = True,
) -> Contract | None:
    if contract_id is None:
        return None
    contract = _get_contract(session, org_id, contract_id)
    if require_available:
        if contract.status != CONTRACT_STATUS_APPROVED:
            raise ContractExpiredError()
        if order_date < contract.effective_date or order_date > contract.expiry_date:
            raise ContractExpiredError()
    if contract.supplier_party_id != supplier_party_id:
        raise ProcurementInvalidError(
            "A contract-linked purchase order must use the contract's supplier."
        )
    if contract.branch_id != branch_id:
        raise ProcurementInvalidError(
            "A contract-linked purchase order must use the contract's branch."
        )
    if contract.currency != currency:
        raise ProcurementInvalidError(
            "A contract-linked purchase order must use the contract's currency."
        )
    return contract


def _validated_po_line_fields(
    session: SASession,
    org_id: uuid.UUID,
    *,
    po: PurchaseOrder,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
    contract_line_id: uuid.UUID | None,
    ordered_quantity: Any,
    unit_id: uuid.UUID,
    price_basis_quantity: Any,
    price_basis_unit_id: uuid.UUID,
    unit_price: Any,
    expected_delivery_date: date | None,
    commercial_terms: Any,
) -> tuple[dict[str, Any], ContractLine | None]:
    common.validate_product(session, org_id, product_id, product_variant_id)
    contract_line: ContractLine | None = None
    if contract_line_id is not None:
        if po.contract_id is None:
            raise ProcurementInvalidError(
                "A purchase order line can reference a contract line only when the "
                "purchase order is linked to that contract."
            )
        contract_line = ContractLineRepository(session).get_in_contract(
            contract_line_id, po.contract_id, org_id
        )
        if contract_line is None:
            raise ContractLineNotFoundError()
        if contract_line.product_id != product_id:
            raise ProcurementInvalidError(
                "A contract-linked line must reference the contract line's product."
            )
        if (
            contract_line.product_variant_id is not None
            and contract_line.product_variant_id != product_variant_id
        ):
            raise ProcurementInvalidError(
                "A contract-linked line must reference the contract line's variant."
            )
    calc = common.prepare_line_calculation(
        session,
        org_id,
        quantity=ordered_quantity,
        unit_id=unit_id,
        price_basis_quantity=price_basis_quantity,
        price_basis_unit_id=price_basis_unit_id,
        unit_price=unit_price,
    )
    if contract_line is not None and calc["dimension_code"] != contract_line.dimension_code:
        raise UnitIncompatibleError()
    notes = common.normalize_terms(commercial_terms, "commercial_terms")
    return (
        {
            **calc,
            "product_id": product_id,
            "product_variant_id": product_variant_id,
            "contract_line_id": contract_line_id,
            "unit_id": unit_id,
            "price_basis_unit_id": price_basis_unit_id,
            "expected_delivery_date": expected_delivery_date,
            "commercial_terms": notes,
        },
        contract_line,
    )


def handle_create_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID,
    supplier_party_id: uuid.UUID,
    order_date: date,
    currency: str,
    contract_id: uuid.UUID | None = None,
    expected_delivery_date: date | None = None,
    delivery_window_start_date: date | None = None,
    delivery_window_end_date: date | None = None,
    external_ref: str | None = None,
    notes: str | None = None,
    delivery_terms: str | None = None,
    payment_terms: str | None = None,
    commercial_terms: str | None = None,
    idempotency_key: str | None = None,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    common.validate_branch(session, org_id, branch_id)
    common.validate_supplier(session, org_id, supplier_party_id)
    common.validate_line_dates(delivery_window_start_date, delivery_window_end_date)
    cleaned_currency = normalize_currency(currency)
    cleaned_external = common.normalize_external_ref(external_ref)
    cleaned_notes = common.normalize_terms(notes, "notes")
    cleaned_delivery = common.normalize_terms(delivery_terms, "delivery_terms")
    cleaned_payment = common.normalize_terms(payment_terms, "payment_terms")
    cleaned_commercial = common.normalize_terms(commercial_terms, "commercial_terms")
    _validate_contract_link(
        session,
        org_id,
        contract_id=contract_id,
        supplier_party_id=supplier_party_id,
        branch_id=branch_id,
        currency=cleaned_currency,
        order_date=order_date,
        require_available=True,
    )
    key = _normalize_idempotency_key(idempotency_key)
    payload = {
        "branch_id": branch_id,
        "supplier_party_id": supplier_party_id,
        "contract_id": contract_id,
        "order_date": order_date,
        "expected_delivery_date": expected_delivery_date,
        "delivery_window_start_date": delivery_window_start_date,
        "delivery_window_end_date": delivery_window_end_date,
        "currency": cleaned_currency,
        "external_ref": cleaned_external,
        "notes": cleaned_notes,
        "delivery_terms": cleaned_delivery,
        "payment_terms": cleaned_payment,
        "commercial_terms": cleaned_commercial,
    }
    digest = common.request_hash(payload)
    if key is not None:
        existing = IdempotencyRepository(session).find(org_id, "purchase_order.create", key)
        if existing is not None:
            if existing.request_hash != digest:
                raise IdempotencyConflictError()
            row = PurchaseOrderRepository(session).get_in_org(existing.resource_id, org_id)
            if row is None:
                raise IdempotencyConflictError()
            return row
    period_key = str(order_date.year)
    sequence = DocumentSequenceRepository(session).next_number(org_id, "purchase_order", period_key)
    po = PurchaseOrder(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        order_number=common.document_number("purchase_order", period_key, sequence),
        supplier_party_id=supplier_party_id,
        contract_id=contract_id,
        order_date=order_date,
        expected_delivery_date=expected_delivery_date,
        delivery_window_start_date=delivery_window_start_date,
        delivery_window_end_date=delivery_window_end_date,
        currency=cleaned_currency,
        status=PO_STATUS_DRAFT,
        external_ref=cleaned_external,
        notes=cleaned_notes,
        delivery_terms=cleaned_delivery,
        payment_terms=cleaned_payment,
        commercial_terms=cleaned_commercial,
        version=0,
        total_amount=Decimal("0.00"),
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    PurchaseOrderRepository(session).add(po)
    if key is not None:
        IdempotencyRepository(session).add(
            IdempotencyRecord(
                id=uuid7(),
                organization_id=org_id,
                operation="purchase_order.create",
                idempotency_key=key,
                request_hash=digest,
                resource_id=po.id,
            )
        )
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_CREATED,
        po=po,
        metadata={"supplier_party_id": str(supplier_party_id), "currency": cleaned_currency},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "purchase_order.create", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                row = PurchaseOrderRepository(session).get_in_org(existing.resource_id, org_id)
                if row is not None:
                    return row
            raise IdempotencyConflictError() from exc
        _raise_for_integrity(exc)
    return po


def _locked_po(
    session: SASession, context: AuthorizationContext, po_id: uuid.UUID
) -> PurchaseOrder:
    po = PurchaseOrderRepository(session).get_for_update(po_id, context.org_id)
    if po is None:
        raise PurchaseOrderNotFoundError()
    return po


def handle_update_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    allowed = {
        "branch_id",
        "supplier_party_id",
        "contract_id",
        "order_date",
        "expected_delivery_date",
        "delivery_window_start_date",
        "delivery_window_end_date",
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
    po = _locked_po(session, context, po_id)
    common.check_expected_version(po.version, expected_version)
    if po.status != PO_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft purchase orders can be edited directly.")
    changed: list[str] = []
    for required_field in (
        "branch_id",
        "supplier_party_id",
        "order_date",
        "currency",
    ):
        if required_field in changes and changes[required_field] is None:
            raise ProcurementInvalidError(f"{required_field} cannot be null.")
    new_branch = changes.get("branch_id", po.branch_id)
    new_supplier = changes.get("supplier_party_id", po.supplier_party_id)
    new_contract = changes.get("contract_id", po.contract_id)
    new_order_date = changes.get("order_date", po.order_date)
    new_currency_raw = changes.get("currency", po.currency)
    new_currency = normalize_currency(new_currency_raw)
    new_start = changes.get("delivery_window_start_date", po.delivery_window_start_date)
    new_end = changes.get("delivery_window_end_date", po.delivery_window_end_date)
    common.validate_line_dates(new_start, new_end)
    if new_branch != po.branch_id:
        common.validate_branch(session, org_id, new_branch)
    if new_supplier != po.supplier_party_id:
        common.validate_supplier(session, org_id, new_supplier)
    if new_contract != po.contract_id:
        lines = PurchaseOrderLineRepository(session).list_for_order(po.id, org_id)
        if any(line.contract_line_id is not None for line in lines):
            raise ProcurementInvalidError(
                "Remove contract-linked lines before changing the contract."
            )
    _validate_contract_link(
        session,
        org_id,
        contract_id=new_contract,
        supplier_party_id=new_supplier,
        branch_id=new_branch,
        currency=new_currency,
        order_date=new_order_date,
        require_available=True,
    )
    if new_branch != po.branch_id:
        po.branch_id = new_branch
        changed.append("branch_id")
    if new_supplier != po.supplier_party_id:
        po.supplier_party_id = new_supplier
        changed.append("supplier_party_id")
    if new_contract != po.contract_id:
        po.contract_id = new_contract
        changed.append("contract_id")
    if new_order_date != po.order_date:
        po.order_date = new_order_date
        changed.append("order_date")
    if (
        "expected_delivery_date" in changes
        and changes["expected_delivery_date"] != po.expected_delivery_date
    ):
        po.expected_delivery_date = changes["expected_delivery_date"]
        changed.append("expected_delivery_date")
    if new_start != po.delivery_window_start_date:
        po.delivery_window_start_date = new_start
        changed.append("delivery_window_start_date")
    if new_end != po.delivery_window_end_date:
        po.delivery_window_end_date = new_end
        changed.append("delivery_window_end_date")
    if new_currency != po.currency:
        po.currency = new_currency
        changed.append("currency")
    if "external_ref" in changes:
        cleaned = common.normalize_external_ref(changes["external_ref"])
        if cleaned != po.external_ref:
            po.external_ref = cleaned
            changed.append("external_ref")
    for field in ("notes", "delivery_terms", "payment_terms", "commercial_terms"):
        if field in changes:
            cleaned = common.normalize_terms(changes[field], field)
            if cleaned != getattr(po, field):
                setattr(po, field, cleaned)
                changed.append(field)
    if not changed:
        return po
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_UPDATED,
        po=po,
        metadata={"changed_fields": sorted(changed)},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return po


def handle_add_purchase_order_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
    product_id: uuid.UUID,
    ordered_quantity: Any,
    unit_id: uuid.UUID,
    price_basis_quantity: Any,
    price_basis_unit_id: uuid.UUID,
    unit_price: Any,
    product_variant_id: uuid.UUID | None = None,
    contract_line_id: uuid.UUID | None = None,
    expected_delivery_date: date | None = None,
    commercial_terms: str | None = None,
    expected_version: int | None = None,
) -> PurchaseOrderLine:
    if not context.has(perms.PURCHASE_ORDERS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    common.check_expected_version(po.version, expected_version)
    if po.status != PO_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft purchase order lines can be edited.")
    fields, _contract_line = _validated_po_line_fields(
        session,
        org_id,
        po=po,
        product_id=product_id,
        product_variant_id=product_variant_id,
        contract_line_id=contract_line_id,
        ordered_quantity=ordered_quantity,
        unit_id=unit_id,
        price_basis_quantity=price_basis_quantity,
        price_basis_unit_id=price_basis_unit_id,
        unit_price=unit_price,
        expected_delivery_date=expected_delivery_date,
        commercial_terms=commercial_terms,
    )
    repo = PurchaseOrderLineRepository(session)
    line = PurchaseOrderLine(
        id=uuid7(),
        organization_id=org_id,
        purchase_order_id=po.id,
        line_number=repo.next_line_number(po.id),
        product_id=fields["product_id"],
        product_variant_id=fields["product_variant_id"],
        contract_line_id=fields["contract_line_id"],
        ordered_quantity=fields["quantity"],
        unit_id=fields["unit_id"],
        unit_code_snapshot=fields["unit_code_snapshot"],
        unit_factor_snapshot=fields["unit_factor_snapshot"],
        price_basis_quantity=fields["price_basis_quantity"],
        price_basis_unit_id=fields["price_basis_unit_id"],
        price_basis_unit_code_snapshot=fields["price_basis_unit_code_snapshot"],
        price_basis_unit_factor_snapshot=fields["price_basis_unit_factor_snapshot"],
        dimension_code=fields["dimension_code"],
        unit_price=fields["unit_price"],
        line_amount=fields["line_amount"],
        calculation_trace=fields["calculation_trace"],
        expected_delivery_date=fields["expected_delivery_date"],
        commercial_terms=fields["commercial_terms"],
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(line)
    session.flush()
    common.recompute_po_total(session, po, org_id)
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_UPDATED,
        po=po,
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


def handle_update_purchase_order_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
    line_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> PurchaseOrderLine:
    if not context.has(perms.PURCHASE_ORDERS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    allowed = {
        "product_id",
        "product_variant_id",
        "contract_line_id",
        "ordered_quantity",
        "unit_id",
        "price_basis_quantity",
        "price_basis_unit_id",
        "unit_price",
        "expected_delivery_date",
        "commercial_terms",
    }
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    po = _locked_po(session, context, po_id)
    common.check_expected_version(po.version, expected_version)
    if po.status != PO_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft purchase order lines can be edited.")
    repo = PurchaseOrderLineRepository(session)
    line = repo.get_for_update(line_id, po_id, org_id)
    if line is None:
        raise PurchaseOrderLineNotFoundError()
    fields, _contract_line = _validated_po_line_fields(
        session,
        org_id,
        po=po,
        product_id=changes.get("product_id", line.product_id),
        product_variant_id=changes.get("product_variant_id", line.product_variant_id),
        contract_line_id=changes.get("contract_line_id", line.contract_line_id),
        ordered_quantity=changes.get("ordered_quantity", line.ordered_quantity),
        unit_id=changes.get("unit_id", line.unit_id),
        price_basis_quantity=changes.get("price_basis_quantity", line.price_basis_quantity),
        price_basis_unit_id=changes.get("price_basis_unit_id", line.price_basis_unit_id),
        unit_price=changes.get("unit_price", line.unit_price),
        expected_delivery_date=changes.get("expected_delivery_date", line.expected_delivery_date),
        commercial_terms=changes.get("commercial_terms", line.commercial_terms),
    )
    line.product_id = fields["product_id"]
    line.product_variant_id = fields["product_variant_id"]
    line.contract_line_id = fields["contract_line_id"]
    line.ordered_quantity = fields["quantity"]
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
    line.expected_delivery_date = fields["expected_delivery_date"]
    line.commercial_terms = fields["commercial_terms"]
    line.updated_by_id = context.user_id
    session.flush()
    common.recompute_po_total(session, po, org_id)
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_UPDATED,
        po=po,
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


def handle_delete_purchase_order_line(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
    line_id: uuid.UUID,
    expected_version: int | None = None,
) -> None:
    if not context.has(perms.PURCHASE_ORDERS_UPDATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    common.check_expected_version(po.version, expected_version)
    if po.status != PO_STATUS_DRAFT:
        raise InvalidTransitionError("Only draft purchase order lines can be deleted.")
    repo = PurchaseOrderLineRepository(session)
    line = repo.get_for_update(line_id, po_id, org_id)
    if line is None:
        raise PurchaseOrderLineNotFoundError()
    line_number = line.line_number
    repo.delete(line)
    session.flush()
    common.recompute_po_total(session, po, org_id)
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_UPDATED,
        po=po,
        metadata={"changed_fields": ["lines"], "deleted_line_number": line_number},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)


def _validate_po_references(
    session: SASession,
    po: PurchaseOrder,
    *,
    validate_contract_window: bool,
) -> list[PurchaseOrderLine]:
    org_id = po.organization_id
    common.validate_branch(session, org_id, po.branch_id)
    common.validate_supplier(session, org_id, po.supplier_party_id)
    contract = _validate_contract_link(
        session,
        org_id,
        contract_id=po.contract_id,
        supplier_party_id=po.supplier_party_id,
        branch_id=po.branch_id,
        currency=po.currency,
        order_date=po.order_date,
        require_available=validate_contract_window,
    )
    lines = PurchaseOrderLineRepository(session).list_for_order(po.id, org_id)
    common.require_non_empty_lines(bool(lines), "Purchase order")
    for line in lines:
        common.validate_product(session, org_id, line.product_id, line.product_variant_id)
        common.prepare_line_calculation(
            session,
            org_id,
            quantity=line.ordered_quantity,
            unit_id=line.unit_id,
            price_basis_quantity=line.price_basis_quantity,
            price_basis_unit_id=line.price_basis_unit_id,
            unit_price=line.unit_price,
        )
        if line.contract_line_id is None:
            continue
        if contract is None:
            raise ProcurementInvalidError(
                "A contract-linked line requires the order to reference its contract."
            )
        contract_line = ContractLineRepository(session).get_in_contract(
            line.contract_line_id, contract.id, org_id
        )
        if contract_line is None:
            raise ContractLineNotFoundError()
        if contract_line.product_id != line.product_id:
            raise ProcurementInvalidError(
                "A contract-linked line must reference the contract line's product."
            )
        if (
            contract_line.product_variant_id is not None
            and contract_line.product_variant_id != line.product_variant_id
        ):
            raise ProcurementInvalidError(
                "A contract-linked line must reference the contract line's variant."
            )
        if line.dimension_code != contract_line.dimension_code:
            raise UnitIncompatibleError()
    return lines


def handle_submit_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_SUBMIT):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    if po.status == PO_STATUS_PENDING_APPROVAL:
        return po
    assert_transition(po.status, PO_STATUS_PENDING_APPROVAL, PO_TRANSITIONS)
    _validate_po_references(session, po, validate_contract_window=True)
    po.status = PO_STATUS_PENDING_APPROVAL
    po.submitted_at = datetime.now(UTC)
    po.submitted_by_id = context.user_id
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_SUBMITTED,
        po=po,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return po


def handle_approve_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_APPROVE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    if po.status in (PO_STATUS_APPROVED, PO_STATUS_ISSUED):
        return po
    assert_transition(po.status, PO_STATUS_APPROVED, PO_TRANSITIONS)
    lines = _validate_po_references(session, po, validate_contract_window=True)
    contract: Contract | None = None
    if po.contract_id is not None:
        # Serialize all allocations for this contract before re-reading consumed rows.
        lock_contract_allocation(session, po.contract_id)
        contract = _get_contract(session, org_id, po.contract_id, for_update=True)
        if contract.status != CONTRACT_STATUS_APPROVED:
            raise ContractExpiredError()
        if po.order_date < contract.effective_date or po.order_date > contract.expiry_date:
            raise ContractExpiredError()
        if contract.supplier_party_id != po.supplier_party_id:
            raise ProcurementInvalidError("Purchase order supplier does not match the contract.")
        if contract.branch_id != po.branch_id:
            raise ProcurementInvalidError("Purchase order branch does not match the contract.")
        if contract.currency != po.currency:
            raise ProcurementInvalidError("Purchase order currency does not match the contract.")
        contract_lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
        contract_by_id = {line.id: line for line in contract_lines}
        allocated = allocated_by_contract_line(session, org_id, contract.id, contract_lines)
        requested: dict[uuid.UUID, Decimal] = {}
        for line in lines:
            if line.contract_line_id is None:
                continue
            contract_line = contract_by_id.get(line.contract_line_id)
            if contract_line is None:
                raise ContractLineNotFoundError()
            converted = convert_snapshot_quantity(
                Decimal(line.ordered_quantity),
                Decimal(line.unit_factor_snapshot),
                Decimal(contract_line.unit_factor_snapshot),
            )
            requested[contract_line.id] = requested.get(contract_line.id, Decimal("0")) + converted
        for contract_line_id, requested_qty in requested.items():
            contract_line = contract_by_id[contract_line_id]
            assert_allocation_available(
                Decimal(contract_line.contracted_quantity),
                None
                if contract_line.quantity_tolerance_percent is None
                else Decimal(contract_line.quantity_tolerance_percent),
                allocated.get(contract_line_id, Decimal("0")),
                requested_qty,
            )
    po.status = PO_STATUS_APPROVED
    po.approved_at = datetime.now(UTC)
    po.approved_by_id = context.user_id
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_APPROVED,
        po=po,
        metadata={"approved_by_id": str(context.user_id)},
    )
    if po.contract_id is not None and any(line.contract_line_id for line in lines):
        _audit_allocation_changed(
            session,
            context,
            contract_id=po.contract_id,
            po_id=po.id,
            action_detail="approved_order_consumed",
        )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return po


def handle_issue_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_ISSUE):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    if po.status == PO_STATUS_ISSUED:
        return po
    assert_transition(po.status, PO_STATUS_ISSUED, PO_TRANSITIONS)
    po.status = PO_STATUS_ISSUED
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_ISSUED,
        po=po,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return po


def handle_cancel_purchase_order(
    session: SASession,
    context: AuthorizationContext,
    *,
    po_id: uuid.UUID,
    reason: str | None = None,
) -> PurchaseOrder:
    if not context.has(perms.PURCHASE_ORDERS_CANCEL):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    po = _locked_po(session, context, po_id)
    if po.status == PO_STATUS_CANCELLED:
        return po
    if PurchaseReceiptRepository(session).has_posted_for_purchase_order(context.org_id, po.id):
        raise PurchaseOrderInUseError()
    was_consuming = po.status in (PO_STATUS_APPROVED, PO_STATUS_ISSUED)
    assert_transition(po.status, PO_STATUS_CANCELLED, PO_TRANSITIONS)
    if po.contract_id is not None and was_consuming:
        lock_contract_allocation(session, po.contract_id)
        _get_contract(session, context.org_id, po.contract_id, for_update=True)
    cleaned_reason = common.normalize_reason(reason, "reason")
    po.status = PO_STATUS_CANCELLED
    po.cancelled_at = datetime.now(UTC)
    po.cancelled_by_id = context.user_id
    po.cancel_reason = cleaned_reason
    po.updated_by_id = context.user_id
    po.version += 1
    _audit_po(
        session,
        context,
        action=PROCUREMENT_PURCHASE_ORDER_CANCELLED,
        po=po,
        metadata={"reason": cleaned_reason, "released_allocation": was_consuming},
    )
    if po.contract_id is not None and was_consuming:
        _audit_allocation_changed(
            session,
            context,
            contract_id=po.contract_id,
            po_id=po.id,
            action_detail="cancelled_order_released",
        )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return po
