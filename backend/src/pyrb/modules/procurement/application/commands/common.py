"""Shared procurement command helpers (no commits here; handlers own commits)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, require_active_organization
from pyrb.modules.mdm import get_party, get_product, get_unit, get_variant, has_active_role
from pyrb.modules.org import get_branch
from pyrb.modules.procurement.domain.errors import (
    BranchUnavailableError,
    ProcurementInvalidError,
    ProductNotEligibleError,
    SupplierNotEligibleError,
    UnitIncompatibleError,
    VersionConflictError,
)
from pyrb.modules.procurement.domain.rules import (
    compute_line_amount,
    normalize_optional_text,
    normalize_required_text,
    price_for_db,
    quantity_for_db,
    sum_money,
    validate_date_order,
    validate_optional_tolerance,
    validate_positive_factor,
    validate_quantity,
    validate_unit_price,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    ContractLine,
    PurchaseOrder,
    PurchaseOrderLine,
)


def require_org_write(session: SASession, context: AuthorizationContext) -> uuid.UUID:
    require_active_organization(session, context.org_id)
    return context.org_id


def validate_branch(session: SASession, org_id: uuid.UUID, branch_id: uuid.UUID) -> None:
    branch = get_branch(session, branch_id, org_id)
    if branch is None or branch.status != "active":
        raise BranchUnavailableError()


def validate_supplier(session: SASession, org_id: uuid.UUID, supplier_id: uuid.UUID) -> None:
    party = get_party(session, supplier_id, org_id)
    if (
        party is None
        or party.status != "active"
        or not has_active_role(session, org_id, supplier_id, "supplier")
    ):
        raise SupplierNotEligibleError()


def validate_product(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    variant_id: uuid.UUID | None,
) -> None:
    product = get_product(session, product_id, org_id)
    if product is None or product.status != "active" or product.product_type != "goods":
        raise ProductNotEligibleError()
    if variant_id is not None:
        variant = get_variant(session, org_id, product_id, variant_id)
        if variant is None or not variant.is_active:
            raise ProductNotEligibleError()


def unit_snapshot(
    session: SASession,
    org_id: uuid.UUID,
    unit_id: uuid.UUID,
) -> tuple[str, Decimal, str]:
    unit = get_unit(session, unit_id, org_id)
    if unit is None or not unit.is_active:
        raise UnitIncompatibleError()
    return unit.code, validate_positive_factor(unit.factor_to_canonical), unit.dimension_code


def prepare_line_calculation(
    session: SASession,
    org_id: uuid.UUID,
    *,
    quantity: Any,
    unit_id: uuid.UUID,
    price_basis_quantity: Any,
    price_basis_unit_id: uuid.UUID,
    unit_price: Any,
) -> dict[str, Any]:
    """Validate units/decimals and compute server-side line amount + trace."""
    qty = validate_quantity(quantity)
    basis_qty = validate_quantity(price_basis_quantity, field="price_basis_quantity")
    price = validate_unit_price(unit_price)
    unit_code, unit_factor, unit_dim = unit_snapshot(session, org_id, unit_id)
    basis_code, basis_factor, basis_dim = unit_snapshot(session, org_id, price_basis_unit_id)
    if unit_dim != basis_dim:
        raise UnitIncompatibleError()
    amount, trace = compute_line_amount(qty, unit_factor, basis_qty, basis_factor, price)
    return {
        "quantity": qty,
        "unit_code_snapshot": unit_code,
        "unit_factor_snapshot": unit_factor,
        "price_basis_quantity": basis_qty,
        "price_basis_unit_code_snapshot": basis_code,
        "price_basis_unit_factor_snapshot": basis_factor,
        "dimension_code": unit_dim,
        "unit_price": price,
        "line_amount": amount,
        "calculation_trace": trace,
    }


def normalize_terms(value: Any, field: str) -> str | None:
    return normalize_optional_text(value, field=field, max_length=20000)


def normalize_external_ref(value: Any) -> str | None:
    return normalize_optional_text(value, field="external_ref", max_length=64)


def normalize_reason(value: Any, field: str = "reason") -> str | None:
    return normalize_optional_text(value, field=field, max_length=2000)


def validate_line_dates(
    start: date | None,
    end: date | None,
) -> None:
    validate_date_order(
        start,
        end,
        start_field="delivery_window_start_date",
        end_field="delivery_window_end_date",
    )


def validate_tolerance(raw: Any) -> Decimal | None:
    return validate_optional_tolerance(raw)


def recompute_contract_total(
    session: SASession,
    contract: Contract,
    org_id: uuid.UUID,
) -> Decimal:
    lines = (
        session.query(ContractLine)
        .filter(
            ContractLine.contract_id == contract.id,
            ContractLine.organization_id == org_id,
        )
        .order_by(ContractLine.line_number)
        .all()
    )
    total = sum_money([Decimal(line.line_amount) for line in lines])
    contract.total_amount = total
    return total


def recompute_po_total(
    session: SASession,
    po: PurchaseOrder,
    org_id: uuid.UUID,
) -> Decimal:
    lines = (
        session.query(PurchaseOrderLine)
        .filter(
            PurchaseOrderLine.purchase_order_id == po.id,
            PurchaseOrderLine.organization_id == org_id,
        )
        .order_by(PurchaseOrderLine.line_number)
        .all()
    )
    total = sum_money([Decimal(line.line_amount) for line in lines])
    po.total_amount = total
    return total


def document_number(document_type: str, period_key: str, sequence: int) -> str:
    prefix = "PC" if document_type == "contract" else "PO"
    return f"{prefix}-{period_key}-{sequence:06d}"


def check_expected_version(current: int, expected: int | None) -> None:
    if expected is not None and expected != current:
        raise VersionConflictError()


def request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def contract_snapshot(contract: Contract, lines: list[ContractLine]) -> dict[str, Any]:
    return {
        "id": str(contract.id),
        "organization_id": str(contract.organization_id),
        "branch_id": str(contract.branch_id),
        "contract_number": contract.contract_number,
        "supplier_party_id": str(contract.supplier_party_id),
        "contract_date": contract.contract_date.isoformat(),
        "effective_date": contract.effective_date.isoformat(),
        "expiry_date": contract.expiry_date.isoformat(),
        "currency": contract.currency,
        "revision": contract.revision,
        "revision_status": "approved",
        "external_ref": contract.external_ref,
        "notes": contract.notes,
        "delivery_terms": contract.delivery_terms,
        "payment_terms": contract.payment_terms,
        "commercial_terms": contract.commercial_terms,
        "total_amount": format(Decimal(contract.total_amount), "f"),
        "submitted_at": _iso(contract.submitted_at),
        "submitted_by_id": None
        if contract.submitted_by_id is None
        else str(contract.submitted_by_id),
        "approved_at": _iso(contract.approved_at),
        "approved_by_id": None if contract.approved_by_id is None else str(contract.approved_by_id),
        "lines": [
            {
                "id": str(line.id),
                "line_number": line.line_number,
                "product_id": str(line.product_id),
                "product_variant_id": None
                if line.product_variant_id is None
                else str(line.product_variant_id),
                "contracted_quantity": format(
                    quantity_for_db(Decimal(line.contracted_quantity)), "f"
                ),
                "unit_id": str(line.unit_id),
                "unit_code_snapshot": line.unit_code_snapshot,
                "unit_factor_snapshot": format(Decimal(line.unit_factor_snapshot), "f"),
                "price_basis_quantity": format(
                    quantity_for_db(Decimal(line.price_basis_quantity)), "f"
                ),
                "price_basis_unit_id": str(line.price_basis_unit_id),
                "price_basis_unit_code_snapshot": line.price_basis_unit_code_snapshot,
                "price_basis_unit_factor_snapshot": format(
                    Decimal(line.price_basis_unit_factor_snapshot), "f"
                ),
                "dimension_code": line.dimension_code,
                "unit_price": format(price_for_db(Decimal(line.unit_price)), "f"),
                "quantity_tolerance_percent": None
                if line.quantity_tolerance_percent is None
                else format(Decimal(line.quantity_tolerance_percent), "f"),
                "delivery_window_start_date": None
                if line.delivery_window_start_date is None
                else line.delivery_window_start_date.isoformat(),
                "delivery_window_end_date": None
                if line.delivery_window_end_date is None
                else line.delivery_window_end_date.isoformat(),
                "commercial_notes": line.commercial_notes,
                "line_amount": format(Decimal(line.line_amount), "f"),
                "calculation_trace": dict(line.calculation_trace),
            }
            for line in lines
        ],
    }


def require_non_empty_lines(has_lines: bool, document_label: str) -> None:
    if not has_lines:
        raise ProcurementInvalidError(f"{document_label} must have at least one line.")


def normalize_required_reason(value: Any) -> str:
    return normalize_required_text(value, field="reason", max_length=2000)
