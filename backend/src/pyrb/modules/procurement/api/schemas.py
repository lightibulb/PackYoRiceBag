"""Procurement HTTP edge schemas (P3.1). Shape validation only.

Protected fields (ids, number, status, revision, version, totals, approval and
cancellation metadata, organization_id, actors) are ABSENT from request models:
mass assignment is impossible by construction. Decimal values serialize as JSON
strings via pydantic v2, never binary floats.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ContractCreateRequest(BaseModel):
    branch_id: uuid.UUID
    supplier_party_id: uuid.UUID
    contract_date: date
    effective_date: date
    expiry_date: date
    currency: str = Field(min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class ContractUpdateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class ContractLineCreateRequest(BaseModel):
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None = None
    contracted_quantity: Decimal
    unit_id: uuid.UUID
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    unit_price: Decimal
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractLineUpdateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    product_variant_id: uuid.UUID | None = None
    contracted_quantity: Decimal | None = None
    unit_id: uuid.UUID | None = None
    price_basis_quantity: Decimal | None = None
    price_basis_unit_id: uuid.UUID | None = None
    unit_price: Decimal | None = None
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractLineAmendRequest(BaseModel):
    line_id: uuid.UUID
    contracted_quantity: Decimal | None = None
    unit_price: Decimal | None = None
    price_basis_quantity: Decimal | None = None
    quantity_tolerance_percent: Decimal | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    commercial_notes: str | None = None


class ContractAmendRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    effective_date: date | None = None
    expiry_date: date | None = None
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None
    lines: list[ContractLineAmendRequest] | None = None


class ReasonRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class ContractLineResponse(BaseModel):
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


class ContractResponse(BaseModel):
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


class ContractDetailResponse(BaseModel):
    contract: ContractResponse
    lines: list[ContractLineResponse]


class PurchaseOrderCreateRequest(BaseModel):
    branch_id: uuid.UUID
    supplier_party_id: uuid.UUID
    contract_id: uuid.UUID | None = None
    order_date: date
    expected_delivery_date: date | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    currency: str = Field(min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class PurchaseOrderUpdateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    supplier_party_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    order_date: date | None = None
    expected_delivery_date: date | None = None
    delivery_window_start_date: date | None = None
    delivery_window_end_date: date | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    external_ref: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    delivery_terms: str | None = None
    payment_terms: str | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineCreateRequest(BaseModel):
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None = None
    contract_line_id: uuid.UUID | None = None
    ordered_quantity: Decimal
    unit_id: uuid.UUID
    price_basis_quantity: Decimal
    price_basis_unit_id: uuid.UUID
    unit_price: Decimal
    expected_delivery_date: date | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineUpdateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    product_variant_id: uuid.UUID | None = None
    contract_line_id: uuid.UUID | None = None
    ordered_quantity: Decimal | None = None
    unit_id: uuid.UUID | None = None
    price_basis_quantity: Decimal | None = None
    price_basis_unit_id: uuid.UUID | None = None
    unit_price: Decimal | None = None
    expected_delivery_date: date | None = None
    commercial_terms: str | None = None


class PurchaseOrderLineResponse(BaseModel):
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


class PurchaseOrderResponse(BaseModel):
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


class PurchaseOrderDetailResponse(BaseModel):
    purchase_order: PurchaseOrderResponse
    lines: list[PurchaseOrderLineResponse]
