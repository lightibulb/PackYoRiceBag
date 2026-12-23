"""Inventory receiving/reversal services (P3.4 minimal approved subset).

Called by procurement receipt handlers inside the caller's transaction. These
functions NEVER commit, begin, or roll back. They append immutable lot,
transaction, and movement rows, and maintain the transactional balance row in
the same unit of work.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.inventory.application.dto import (
    InboundStockResult,
    ReversalStockResult,
)
from pyrb.modules.inventory.domain.errors import (
    InventoryInvalidError,
    InventoryLotConflictError,
    InventoryQuantityUnavailableError,
)
from pyrb.modules.inventory.domain.rules import (
    CANONICAL_UNIT_CODE,
    CONDITION_UNRESTRICTED,
    CUSTODY_OWNED,
    MOVEMENT_KIND_RECEIPT,
    MOVEMENT_KIND_REVERSAL,
    STAGE_PADDY,
    TRANSACTION_TYPE_RECEIPT,
    TRANSACTION_TYPE_REVERSAL,
    assert_balance_available,
    signed_movement_quantity,
    validate_positive_quantity,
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
from pyrb.platform.ids import uuid7

SOURCE_MODULE_PROCUREMENT = "procurement"


def receive_purchase_lot(
    session: SASession,
    *,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    actor_id: uuid.UUID,
    receipt_id: uuid.UUID,
    receipt_number: str,
    location_id: uuid.UUID,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
    supplier_party_id: uuid.UUID | None,
    quantity: Any,
    lot_code: str | None = None,
) -> InboundStockResult:
    """Create one traceable lot + receipt transaction/movement/balance."""
    qty = validate_positive_quantity(quantity, field="inventory_quantity")
    code = lot_code or f"LOT-{receipt_number}"
    lot_repo = InventoryLotRepository(session)
    txn_repo = StockTransactionRepository(session)
    movement_repo = StockMovementRepository(session)
    balance_repo = StockBalanceRepository(session)
    if (
        lot_repo.get_by_origin(
            org_id,
            origin_module=SOURCE_MODULE_PROCUREMENT,
            origin_document_id=receipt_id,
        )
        is not None
    ):
        raise InventoryLotConflictError("An inventory lot already exists for this receipt.")
    if (
        txn_repo.get_by_source(
            org_id,
            source_module=SOURCE_MODULE_PROCUREMENT,
            source_document_id=receipt_id,
            transaction_type=TRANSACTION_TYPE_RECEIPT,
        )
        is not None
    ):
        raise InventoryLotConflictError("A stock transaction already exists for this receipt.")
    if lot_repo.get_by_code(org_id, code) is not None:
        raise InventoryLotConflictError("The inventory lot code already exists.")

    now = datetime.now(UTC)
    lot = InventoryLot(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        lot_code=code,
        product_id=product_id,
        product_variant_id=product_variant_id,
        supplier_party_id=supplier_party_id,
        owner_party_id=None,
        custody_class=CUSTODY_OWNED,
        stage_code=STAGE_PADDY,
        condition_code=CONDITION_UNRESTRICTED,
        origin_module=SOURCE_MODULE_PROCUREMENT,
        origin_document_id=receipt_id,
        origin_document_number=receipt_number,
        created_by_id=actor_id,
    )
    lot_repo.add(lot)
    session.flush()

    transaction = StockTransaction(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        transaction_type=TRANSACTION_TYPE_RECEIPT,
        source_module=SOURCE_MODULE_PROCUREMENT,
        source_document_id=receipt_id,
        source_document_number=receipt_number,
        reversal_of_transaction_id=None,
        posted_at=now,
        posted_by_id=actor_id,
    )
    txn_repo.add(transaction)
    session.flush()

    movement = StockMovement(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        transaction_id=transaction.id,
        sequence_no=1,
        movement_kind=MOVEMENT_KIND_RECEIPT,
        location_id=location_id,
        product_id=product_id,
        product_variant_id=product_variant_id,
        lot_id=lot.id,
        owner_party_id=None,
        custody_class=CUSTODY_OWNED,
        stage_code=STAGE_PADDY,
        condition_code=CONDITION_UNRESTRICTED,
        quantity_delta=qty,
        unit_code=CANONICAL_UNIT_CODE,
        source_module=SOURCE_MODULE_PROCUREMENT,
        source_document_id=receipt_id,
        source_line_no=1,
        source_document_number=receipt_number,
        posted_at=now,
        posted_by_id=actor_id,
    )
    movement_repo.add(movement)
    session.flush()

    balance = StockBalance(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        location_id=location_id,
        product_id=product_id,
        product_variant_id=product_variant_id,
        lot_id=lot.id,
        owner_party_id=None,
        custody_class=CUSTODY_OWNED,
        stage_code=STAGE_PADDY,
        condition_code=CONDITION_UNRESTRICTED,
        on_hand_qty=qty,
        reserved_qty=Decimal("0"),
    )
    balance_repo.add(balance)
    session.flush()
    return InboundStockResult(
        lot_id=lot.id,
        lot_code=lot.lot_code,
        transaction_id=transaction.id,
        movement_id=movement.id,
        balance_id=balance.id,
        quantity=qty,
        unit_code=CANONICAL_UNIT_CODE,
        location_id=location_id,
        posted_at=now,
    )


def reverse_purchase_lot(
    session: SASession,
    *,
    org_id: uuid.UUID,
    actor_id: uuid.UUID,
    receipt_id: uuid.UUID,
    receipt_number: str,
    original_transaction_id: uuid.UUID,
) -> ReversalStockResult:
    """Create a compensating movement reversing a posted purchase receipt."""
    txn_repo = StockTransactionRepository(session)
    movement_repo = StockMovementRepository(session)
    balance_repo = StockBalanceRepository(session)
    original = txn_repo.get_in_org(original_transaction_id, org_id)
    if original is None:
        raise InventoryInvalidError("The original stock transaction does not exist.")
    if (
        original.transaction_type != TRANSACTION_TYPE_RECEIPT
        or original.source_module != SOURCE_MODULE_PROCUREMENT
        or original.source_document_id != receipt_id
    ):
        raise InventoryInvalidError("The stock transaction is not a purchase receipt posting.")
    if (
        txn_repo.get_by_source(
            org_id,
            source_module=SOURCE_MODULE_PROCUREMENT,
            source_document_id=receipt_id,
            transaction_type=TRANSACTION_TYPE_REVERSAL,
        )
        is not None
    ):
        raise InventoryLotConflictError("This purchase receipt has already been reversed.")
    movements = movement_repo.list_for_transaction(original.id, org_id)
    if len(movements) != 1 or movements[0].movement_kind != MOVEMENT_KIND_RECEIPT:
        raise InventoryInvalidError("The original receipt transaction has no single receipt line.")
    original_movement = movements[0]
    quantity = abs(Decimal(original_movement.quantity_delta))
    balance = balance_repo.get_by_key(
        org_id=org_id,
        branch_id=original_movement.branch_id,
        location_id=original_movement.location_id,
        product_id=original_movement.product_id,
        product_variant_id=original_movement.product_variant_id,
        lot_id=original_movement.lot_id,
        owner_party_id=original_movement.owner_party_id,
        custody_class=original_movement.custody_class,
        stage_code=original_movement.stage_code,
        condition_code=original_movement.condition_code,
        for_update=True,
    )
    if balance is None:
        raise InventoryQuantityUnavailableError()
    assert_balance_available(
        Decimal(balance.on_hand_qty),
        Decimal(balance.reserved_qty),
        quantity,
    )
    now = datetime.now(UTC)
    reversal_txn = StockTransaction(
        id=uuid7(),
        organization_id=org_id,
        branch_id=original_movement.branch_id,
        transaction_type=TRANSACTION_TYPE_REVERSAL,
        source_module=SOURCE_MODULE_PROCUREMENT,
        source_document_id=receipt_id,
        source_document_number=receipt_number,
        reversal_of_transaction_id=original.id,
        posted_at=now,
        posted_by_id=actor_id,
    )
    txn_repo.add(reversal_txn)
    session.flush()
    reversal_movement = StockMovement(
        id=uuid7(),
        organization_id=org_id,
        branch_id=original_movement.branch_id,
        transaction_id=reversal_txn.id,
        sequence_no=1,
        movement_kind=MOVEMENT_KIND_REVERSAL,
        location_id=original_movement.location_id,
        product_id=original_movement.product_id,
        product_variant_id=original_movement.product_variant_id,
        lot_id=original_movement.lot_id,
        owner_party_id=original_movement.owner_party_id,
        custody_class=original_movement.custody_class,
        stage_code=original_movement.stage_code,
        condition_code=original_movement.condition_code,
        quantity_delta=signed_movement_quantity(MOVEMENT_KIND_REVERSAL, quantity),
        unit_code=CANONICAL_UNIT_CODE,
        source_module=SOURCE_MODULE_PROCUREMENT,
        source_document_id=receipt_id,
        source_line_no=original_movement.source_line_no,
        source_document_number=receipt_number,
        posted_at=now,
        posted_by_id=actor_id,
    )
    movement_repo.add(reversal_movement)
    session.flush()
    balance.on_hand_qty = Decimal(balance.on_hand_qty) - quantity
    session.flush()
    return ReversalStockResult(
        transaction_id=reversal_txn.id,
        movement_id=reversal_movement.id,
        balance_id=balance.id,
        quantity=quantity,
        unit_code=CANONICAL_UNIT_CODE,
        posted_at=now,
    )
