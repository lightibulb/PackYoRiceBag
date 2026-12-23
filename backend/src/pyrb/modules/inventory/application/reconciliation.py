"""Inventory balance verification and rebuild from the movement ledger (P3.4-V8).

ADR-007 / P0.3 D6 require balances to be a derived aggregate of the append-only
stock movement ledger with a zero-drift reconciliation/rebuild procedure. These
services never commit; the caller owns the transaction.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.inventory.application.dto import StockBalanceDrift
from pyrb.modules.inventory.domain.errors import InventoryInvalidError
from pyrb.modules.inventory.domain.rules import quantize_quantity
from pyrb.modules.inventory.infrastructure.models import StockBalance, StockMovement
from pyrb.platform.ids import uuid7

_BalanceKey = tuple[Any, ...]


def _movement_totals(session: SASession, org_id: uuid.UUID) -> dict[_BalanceKey, Decimal]:
    stmt = (
        select(
            StockMovement.branch_id,
            StockMovement.location_id,
            StockMovement.product_id,
            StockMovement.product_variant_id,
            StockMovement.lot_id,
            StockMovement.owner_party_id,
            StockMovement.custody_class,
            StockMovement.stage_code,
            StockMovement.condition_code,
            func.coalesce(func.sum(StockMovement.quantity_delta), 0),
        )
        .where(StockMovement.organization_id == org_id)
        .group_by(
            StockMovement.branch_id,
            StockMovement.location_id,
            StockMovement.product_id,
            StockMovement.product_variant_id,
            StockMovement.lot_id,
            StockMovement.owner_party_id,
            StockMovement.custody_class,
            StockMovement.stage_code,
            StockMovement.condition_code,
        )
    )
    out: dict[_BalanceKey, Decimal] = {}
    for row in session.execute(stmt).all():
        key: _BalanceKey = tuple(row[:9])
        out[key] = Decimal(row[9])
    return out


def _balance_key(row: StockBalance) -> _BalanceKey:
    return (
        row.branch_id,
        row.location_id,
        row.product_id,
        row.product_variant_id,
        row.lot_id,
        row.owner_party_id,
        row.custody_class,
        row.stage_code,
        row.condition_code,
    )


def verify_stock_balances(session: SASession, org_id: uuid.UUID) -> list[StockBalanceDrift]:
    """Return every balance whose on_hand_qty differs from the movement sum."""
    totals = _movement_totals(session, org_id)
    balances = (
        session.execute(select(StockBalance).where(StockBalance.organization_id == org_id))
        .scalars()
        .all()
    )
    drifts: list[StockBalanceDrift] = []
    seen: set[_BalanceKey] = set()
    for balance in balances:
        key = _balance_key(balance)
        seen.add(key)
        expected = quantize_quantity(totals.get(key, Decimal("0")))
        actual = quantize_quantity(Decimal(balance.on_hand_qty))
        if expected != actual:
            drifts.append(
                StockBalanceDrift(
                    balance_id=balance.id,
                    branch_id=balance.branch_id,
                    location_id=balance.location_id,
                    product_id=balance.product_id,
                    product_variant_id=balance.product_variant_id,
                    lot_id=balance.lot_id,
                    owner_party_id=balance.owner_party_id,
                    custody_class=balance.custody_class,
                    stage_code=balance.stage_code,
                    condition_code=balance.condition_code,
                    expected_on_hand_qty=expected,
                    actual_on_hand_qty=actual,
                )
            )
    for key, expected_raw in totals.items():
        if key in seen:
            continue
        expected = quantize_quantity(expected_raw)
        if expected != Decimal("0"):
            drifts.append(
                StockBalanceDrift(
                    balance_id=None,
                    branch_id=key[0],
                    location_id=key[1],
                    product_id=key[2],
                    product_variant_id=key[3],
                    lot_id=key[4],
                    owner_party_id=key[5],
                    custody_class=key[6],
                    stage_code=key[7],
                    condition_code=key[8],
                    expected_on_hand_qty=expected,
                    actual_on_hand_qty=Decimal("0"),
                )
            )
    return drifts


def rebuild_stock_balances(session: SASession, org_id: uuid.UUID) -> int:
    """Recompute on_hand_qty for every balance key from the movement ledger.

    Preserves reserved_qty; refuses a rebuild that would put reserved quantity
    above the recomputed on-hand quantity. Returns the number of rows reconciled.
    """
    totals = _movement_totals(session, org_id)
    balances = (
        session.execute(
            select(StockBalance).where(StockBalance.organization_id == org_id).with_for_update()
        )
        .scalars()
        .all()
    )
    by_key = {_balance_key(row): row for row in balances}
    reconciled = 0
    for balance in balances:
        key = _balance_key(balance)
        expected = quantize_quantity(totals.get(key, Decimal("0")))
        reserved = quantize_quantity(Decimal(balance.reserved_qty))
        if reserved > expected:
            raise InventoryInvalidError(
                "Cannot rebuild balance: reserved quantity exceeds ledger on-hand."
            )
        if Decimal(balance.on_hand_qty) != expected:
            balance.on_hand_qty = expected
            reconciled += 1
    for key, expected_raw in totals.items():
        if key in by_key:
            continue
        expected = quantize_quantity(expected_raw)
        if expected == Decimal("0"):
            continue
        session.add(
            StockBalance(
                id=uuid7(),
                organization_id=org_id,
                branch_id=key[0],
                location_id=key[1],
                product_id=key[2],
                product_variant_id=key[3],
                lot_id=key[4],
                owner_party_id=key[5],
                custody_class=key[6],
                stage_code=key[7],
                condition_code=key[8],
                on_hand_qty=expected,
                reserved_qty=Decimal("0"),
            )
        )
        reconciled += 1
    session.flush()
    return reconciled
