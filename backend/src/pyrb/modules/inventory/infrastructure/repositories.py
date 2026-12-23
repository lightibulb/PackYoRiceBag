"""Inventory repositories. Named-intent, org-scoped, NEVER committing.

Lock order inside the inventory receiving subset is the lot/balance key row
(created by the receipt posting transaction, which already serializes the
source receipt). Stock movement and transaction rows are append-only.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.inventory.infrastructure.models import (
    InventoryLot,
    StockBalance,
    StockMovement,
    StockTransaction,
)


class InventoryLotRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, lot_id: uuid.UUID, org_id: uuid.UUID) -> InventoryLot | None:
        stmt = select(InventoryLot).where(
            InventoryLot.id == lot_id,
            InventoryLot.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_origin(
        self,
        org_id: uuid.UUID,
        *,
        origin_module: str,
        origin_document_id: uuid.UUID,
    ) -> InventoryLot | None:
        stmt = select(InventoryLot).where(
            InventoryLot.organization_id == org_id,
            InventoryLot.origin_module == origin_module,
            InventoryLot.origin_document_id == origin_document_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_ids(
        self, org_id: uuid.UUID, lot_ids: list[uuid.UUID] | set[uuid.UUID]
    ) -> dict[uuid.UUID, InventoryLot]:
        ordered = sorted(set(lot_ids))
        if not ordered:
            return {}
        stmt = select(InventoryLot).where(
            InventoryLot.organization_id == org_id,
            InventoryLot.id.in_(ordered),
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def get_by_code(self, org_id: uuid.UUID, lot_code: str) -> InventoryLot | None:
        stmt = select(InventoryLot).where(
            InventoryLot.organization_id == org_id,
            InventoryLot.lot_code == lot_code,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: InventoryLot) -> None:
        self._session.add(row)


class StockTransactionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, transaction_id: uuid.UUID, org_id: uuid.UUID) -> StockTransaction | None:
        stmt = select(StockTransaction).where(
            StockTransaction.id == transaction_id,
            StockTransaction.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_source(
        self,
        org_id: uuid.UUID,
        *,
        source_module: str,
        source_document_id: uuid.UUID,
        transaction_type: str,
    ) -> StockTransaction | None:
        stmt = select(StockTransaction).where(
            StockTransaction.organization_id == org_id,
            StockTransaction.source_module == source_module,
            StockTransaction.source_document_id == source_document_id,
            StockTransaction.transaction_type == transaction_type,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: StockTransaction) -> None:
        self._session.add(row)


class StockMovementRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, movement_id: uuid.UUID, org_id: uuid.UUID) -> StockMovement | None:
        stmt = select(StockMovement).where(
            StockMovement.id == movement_id,
            StockMovement.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_transaction(
        self, transaction_id: uuid.UUID, org_id: uuid.UUID
    ) -> list[StockMovement]:
        stmt = (
            select(StockMovement)
            .where(
                StockMovement.transaction_id == transaction_id,
                StockMovement.organization_id == org_id,
            )
            .order_by(StockMovement.sequence_no)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_for_source(
        self,
        org_id: uuid.UUID,
        *,
        source_module: str,
        source_document_id: uuid.UUID,
    ) -> list[StockMovement]:
        stmt = (
            select(StockMovement)
            .where(
                StockMovement.organization_id == org_id,
                StockMovement.source_module == source_module,
                StockMovement.source_document_id == source_document_id,
            )
            .order_by(StockMovement.posted_at, StockMovement.sequence_no, StockMovement.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_for_lot(
        self,
        lot_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        limit: int = 200,
        offset: int = 0,
    ) -> list[StockMovement]:
        stmt: Select[Any] = (
            select(StockMovement)
            .where(
                StockMovement.organization_id == org_id,
                StockMovement.lot_id == lot_id,
            )
            .order_by(StockMovement.posted_at, StockMovement.sequence_no, StockMovement.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: StockMovement) -> None:
        self._session.add(row)


class StockBalanceRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def _key_filters(
        self,
        *,
        org_id: uuid.UUID,
        branch_id: uuid.UUID,
        location_id: uuid.UUID,
        product_id: uuid.UUID,
        product_variant_id: uuid.UUID | None,
        lot_id: uuid.UUID,
        owner_party_id: uuid.UUID | None,
        custody_class: str,
        stage_code: str,
        condition_code: str,
    ) -> list[Any]:
        return [
            StockBalance.organization_id == org_id,
            StockBalance.branch_id == branch_id,
            StockBalance.location_id == location_id,
            StockBalance.product_id == product_id,
            StockBalance.product_variant_id.is_(None)
            if product_variant_id is None
            else StockBalance.product_variant_id == product_variant_id,
            StockBalance.lot_id == lot_id,
            StockBalance.owner_party_id.is_(None)
            if owner_party_id is None
            else StockBalance.owner_party_id == owner_party_id,
            StockBalance.custody_class == custody_class,
            StockBalance.stage_code == stage_code,
            StockBalance.condition_code == condition_code,
        ]

    def get_by_key(
        self,
        *,
        org_id: uuid.UUID,
        branch_id: uuid.UUID,
        location_id: uuid.UUID,
        product_id: uuid.UUID,
        product_variant_id: uuid.UUID | None,
        lot_id: uuid.UUID,
        owner_party_id: uuid.UUID | None,
        custody_class: str,
        stage_code: str,
        condition_code: str,
        for_update: bool = False,
    ) -> StockBalance | None:
        filters = self._key_filters(
            org_id=org_id,
            branch_id=branch_id,
            location_id=location_id,
            product_id=product_id,
            product_variant_id=product_variant_id,
            lot_id=lot_id,
            owner_party_id=owner_party_id,
            custody_class=custody_class,
            stage_code=stage_code,
            condition_code=condition_code,
        )
        stmt = select(StockBalance).where(*filters)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_lot(self, lot_id: uuid.UUID, org_id: uuid.UUID) -> list[StockBalance]:
        stmt = (
            select(StockBalance)
            .where(
                StockBalance.organization_id == org_id,
                StockBalance.lot_id == lot_id,
            )
            .order_by(StockBalance.created_at, StockBalance.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: StockBalance) -> None:
        self._session.add(row)
