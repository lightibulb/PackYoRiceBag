"""Inventory read/result DTOs (P3.4 receiving subset)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class InventoryLotView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    lot_code: str
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    supplier_party_id: uuid.UUID | None
    owner_party_id: uuid.UUID | None
    custody_class: str
    stage_code: str
    condition_code: str
    origin_module: str
    origin_document_id: uuid.UUID
    origin_document_number: str
    created_at: datetime
    created_by_id: uuid.UUID


@dataclass(frozen=True)
class StockTransactionView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    transaction_type: str
    source_module: str
    source_document_id: uuid.UUID
    source_document_number: str
    reversal_of_transaction_id: uuid.UUID | None
    posted_at: datetime
    posted_by_id: uuid.UUID
    created_at: datetime


@dataclass(frozen=True)
class StockMovementView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    transaction_id: uuid.UUID
    sequence_no: int
    movement_kind: str
    location_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    lot_id: uuid.UUID
    owner_party_id: uuid.UUID | None
    custody_class: str
    stage_code: str
    condition_code: str
    quantity_delta: Decimal
    unit_code: str
    source_module: str
    source_document_id: uuid.UUID
    source_line_no: int
    source_document_number: str
    posted_at: datetime
    posted_by_id: uuid.UUID
    created_at: datetime


@dataclass(frozen=True)
class StockBalanceView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    location_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    lot_id: uuid.UUID
    owner_party_id: uuid.UUID | None
    custody_class: str
    stage_code: str
    condition_code: str
    on_hand_qty: Decimal
    reserved_qty: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class InboundStockResult:
    lot_id: uuid.UUID
    lot_code: str
    transaction_id: uuid.UUID
    movement_id: uuid.UUID
    balance_id: uuid.UUID
    quantity: Decimal
    unit_code: str
    location_id: uuid.UUID
    posted_at: datetime


@dataclass(frozen=True)
class ReversalStockResult:
    transaction_id: uuid.UUID
    movement_id: uuid.UUID
    balance_id: uuid.UUID
    quantity: Decimal
    unit_code: str
    posted_at: datetime


@dataclass(frozen=True)
class StockBalanceDrift:
    balance_id: uuid.UUID | None
    branch_id: uuid.UUID
    location_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    lot_id: uuid.UUID
    owner_party_id: uuid.UUID | None
    custody_class: str
    stage_code: str
    condition_code: str
    expected_on_hand_qty: Decimal
    actual_on_hand_qty: Decimal
