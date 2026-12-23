"""Inventory read services (P3.4 receiving subset). Org-scoped, read-only."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.inventory.application.dto import (
    InventoryLotView,
    StockBalanceView,
    StockMovementView,
    StockTransactionView,
)
from pyrb.modules.inventory.domain.errors import (
    InventoryLotNotFoundError,
    InventoryTransactionNotFoundError,
)
from pyrb.modules.inventory.infrastructure.models import (
    InventoryLot,
    StockBalance,
    StockMovement,
    StockTransaction,
)
from pyrb.modules.inventory.infrastructure.repositories import (
    InventoryLotRepository,
    StockBalanceRepository,
    StockMovementRepository,
    StockTransactionRepository,
)


def lot_view(row: InventoryLot) -> InventoryLotView:
    return InventoryLotView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        lot_code=row.lot_code,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        supplier_party_id=row.supplier_party_id,
        owner_party_id=row.owner_party_id,
        custody_class=row.custody_class,
        stage_code=row.stage_code,
        condition_code=row.condition_code,
        origin_module=row.origin_module,
        origin_document_id=row.origin_document_id,
        origin_document_number=row.origin_document_number,
        created_at=row.created_at,
        created_by_id=row.created_by_id,
    )


def transaction_view(row: StockTransaction) -> StockTransactionView:
    return StockTransactionView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        transaction_type=row.transaction_type,
        source_module=row.source_module,
        source_document_id=row.source_document_id,
        source_document_number=row.source_document_number,
        reversal_of_transaction_id=row.reversal_of_transaction_id,
        posted_at=row.posted_at,
        posted_by_id=row.posted_by_id,
        created_at=row.created_at,
    )


def movement_view(row: StockMovement) -> StockMovementView:
    return StockMovementView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        transaction_id=row.transaction_id,
        sequence_no=row.sequence_no,
        movement_kind=row.movement_kind,
        location_id=row.location_id,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        lot_id=row.lot_id,
        owner_party_id=row.owner_party_id,
        custody_class=row.custody_class,
        stage_code=row.stage_code,
        condition_code=row.condition_code,
        quantity_delta=Decimal(row.quantity_delta),
        unit_code=row.unit_code,
        source_module=row.source_module,
        source_document_id=row.source_document_id,
        source_line_no=row.source_line_no,
        source_document_number=row.source_document_number,
        posted_at=row.posted_at,
        posted_by_id=row.posted_by_id,
        created_at=row.created_at,
    )


def balance_view(row: StockBalance) -> StockBalanceView:
    return StockBalanceView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        location_id=row.location_id,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        lot_id=row.lot_id,
        owner_party_id=row.owner_party_id,
        custody_class=row.custody_class,
        stage_code=row.stage_code,
        condition_code=row.condition_code,
        on_hand_qty=Decimal(row.on_hand_qty),
        reserved_qty=Decimal(row.reserved_qty),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def get_lot(session: SASession, lot_id: uuid.UUID, org_id: uuid.UUID) -> InventoryLotView:
    row = InventoryLotRepository(session).get_in_org(lot_id, org_id)
    if row is None:
        raise InventoryLotNotFoundError()
    return lot_view(row)


def get_lots_by_ids(
    session: SASession,
    org_id: uuid.UUID,
    lot_ids: list[uuid.UUID] | set[uuid.UUID],
) -> dict[uuid.UUID, InventoryLotView]:
    rows = InventoryLotRepository(session).get_by_ids(org_id, lot_ids)
    return {lot_id: lot_view(row) for lot_id, row in rows.items()}


def get_lot_by_origin(
    session: SASession,
    org_id: uuid.UUID,
    *,
    origin_module: str,
    origin_document_id: uuid.UUID,
) -> InventoryLotView | None:
    row = InventoryLotRepository(session).get_by_origin(
        org_id,
        origin_module=origin_module,
        origin_document_id=origin_document_id,
    )
    return None if row is None else lot_view(row)


def get_transaction(
    session: SASession, transaction_id: uuid.UUID, org_id: uuid.UUID
) -> StockTransactionView:
    row = StockTransactionRepository(session).get_in_org(transaction_id, org_id)
    if row is None:
        raise InventoryTransactionNotFoundError()
    return transaction_view(row)


def list_movements_for_transaction(
    session: SASession, transaction_id: uuid.UUID, org_id: uuid.UUID
) -> list[StockMovementView]:
    if StockTransactionRepository(session).get_in_org(transaction_id, org_id) is None:
        raise InventoryTransactionNotFoundError()
    rows = StockMovementRepository(session).list_for_transaction(transaction_id, org_id)
    return [movement_view(row) for row in rows]


def list_movements_for_source(
    session: SASession,
    org_id: uuid.UUID,
    *,
    source_module: str,
    source_document_id: uuid.UUID,
) -> list[StockMovementView]:
    rows = StockMovementRepository(session).list_for_source(
        org_id,
        source_module=source_module,
        source_document_id=source_document_id,
    )
    return [movement_view(row) for row in rows]


def get_balance_for_lot(
    session: SASession, lot_id: uuid.UUID, org_id: uuid.UUID
) -> list[StockBalanceView]:
    if InventoryLotRepository(session).get_in_org(lot_id, org_id) is None:
        raise InventoryLotNotFoundError()
    rows = StockBalanceRepository(session).get_for_lot(lot_id, org_id)
    return [balance_view(row) for row in rows]
