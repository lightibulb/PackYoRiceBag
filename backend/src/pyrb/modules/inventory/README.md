# Inventory module (P3.4 receiving subset)

This module implements the minimal approved inventory architecture required by
P3.4 (ADR-007, P0.3 D6). It owns schema `inventory`:

- `inventory.lot` — immutable provenance/ownership lot record. P3.4 creates one
  lot per posted purchase receipt (`LOT-<receipt_number>`), mill-owned
  (`owner_party_id NULL`, `custody_class='owned'`), process stage `paddy`,
  condition `unrestricted`. Origin module/document ids preserve reverse
  traceability to the procurement receipt.
- `inventory.stock_transaction` — immutable movement header
  (`purchase_receipt` or `purchase_receipt_reversal`) with source receipt refs,
  posting timestamp/actor, and reversal linkage.
- `inventory.stock_movement` — append-only ledger lines with signed canonical KG
  `quantity_delta`, location, product/variant, lot, ownership/custody/stage/
  condition dimensions, source module/document/line/kind, posting timestamp and
  actor. Unique source key prevents duplicate movements for the same receipt
  line/kind.
- `inventory.stock_balance` — transactional derived aggregate keyed by
  organization/branch/location/product/variant/lot/owner/custody/stage/
  condition, with `on_hand_qty >= 0`, `reserved_qty >= 0`, and
  `reserved_qty <= on_hand_qty`. P3.4 updates it in the same transaction as the
  movement; no other write path exists.

## Ownership and transaction boundary

Procurement receipt handlers own the transaction and call the public inventory
facade (`pyrb.modules.inventory`) inside it. Inventory services never commit,
begin, or roll back. The movement ledger and balance update therefore commit or
roll back atomically with the receipt status, source revalidation, and audit
event.

Locking: receipt posting serializes on the source receipt row, then gate,
ticket, inspection, decision, procurement commitment rows, and finally creates
the new lot/transaction/movement/balance. Reversal locks the receipt then the
balance row `FOR UPDATE` and re-checks available unreserved quantity before
inserting the compensating movement.

## P3.4 receiving/reversal behavior

- Receipt movement quantity is physical canonical KG (`physical_quantity`), never
  the P3.3 commercial quality-adjusted quantity. Commercial deductions do not
  remove physical stock.
- Reversal creates a negative compensating movement and reduces `on_hand_qty`;
  original lot, transaction, and movement rows are preserved. Reversal fails
  closed if availability is insufficient or quantity is reserved.
- No issues, transfers, reservations, counts, adjustments, production, or
  valuation are implemented here; those remain later approved phases. Future
  phases must extend this module's service and preserve the append-only ledger
  and balance invariants.

## Ledger verification and rebuild

`verify_stock_balances(session, org_id)` compares every balance row (and any
movement-only balance key) against the sum of append-only movement deltas and
returns `StockBalanceDrift` entries for zero-tolerance reconciliation.
`rebuild_stock_balances(session, org_id)` recomputes `on_hand_qty` from the
movement ledger, preserves `reserved_qty`, and fails closed if a rebuild would
put reserved quantity above recomputed on-hand. Callers own the transaction.

## Permissions and API

P3.4 exposes receiving through procurement purchase-receipt endpoints and
authorizes those endpoints with procurement capabilities. Receipt detail
includes lot code and inventory movement rows; receipt list filters by lot and
movement/transaction id provide reverse trace. Inventory has no standalone HTTP
routes yet; `inventory/api` keeps the standard empty router facade.

## Tests

- `backend/tests/unit/inventory/test_inventory_rules.py`
- `backend/tests/integration/procurement/test_receipts.py`
- `backend/tests/concurrency/test_procurement_receiving_concurrency.py`
