# D7 — Inventory Architecture

## Independent dimensions (non-negotiable)

Every quantity in the system must resolve through **five independent dimensions**:

1. **Location** — `branch_id`, `warehouse_id`, optional `bin_id`.
2. **Ownership** — `mill_owned | customer_owned | toll_processing | consignment`.
3. **Process stage** — `raw_paddy | dried | conditioned | parboiled | milled | polished | graded | finished | wip:<stage> | byproduct | waste`.
4. **Quality condition** — `good | quarantine | damaged | reprocessable`.
5. **Reservation allocation** — `available | reserved(order_id, qty) | committed(qty)`.

A single lot carries **one** combination of (location, ownership, stage, condition). Reservations are separate rows pointing at lot and order.

**Valuation** is a sixth, orthogonal dimension owned by Cost Accounting; it never appears as a stock quantity.

## Authoritative record

- **Immutable ledger:** `stock_movement` rows are **append-only**. Every movement has a well-known `movement_type` with a fixed sign convention (`RECEIPT_IN` positive, `ISSUE_OUT` negative, `TRANSFER_IN` and `TRANSFER_OUT` paired and net-zero across warehouses).
- **Materialised balance:** `stock_balance` row per (lot, dimension-tuple). Includes `qty_on_hand`, `qty_reserved`, and `qty_available = on_hand - reserved`.
- **Authority:** the *ledger* is authoritative. The balance row is a cache and must equal `SUM(movements.qty)` for the lot at any commit boundary. This is verified by a nightly reconciliation job and can be re-derived on demand.

## Balance update policy

Every movement writes:

1. One `stock_movement` row (append-only).
2. An `UPDATE stock_balance SET qty_on_hand = qty_on_hand + :delta, version = version + 1 WHERE lot_id = :id AND ... FOR UPDATE`.

The `FOR UPDATE` lock is held for the duration of the enclosing transaction. This is the sole writer path to `stock_balance`. **No code path may update `stock_balance` without also inserting a movement in the same transaction.** This is enforced by a `BEFORE UPDATE` trigger on `stock_balance` that refuses updates when a `stock_movement` row was not inserted with the matching `pg_current_xact_id()`, or by a `CHECK`-style assertion in the movement insert trigger. Details in D10.

## Reservation model

Reservations are **first-class rows** (`stock_reservation`) with columns `lot_id`, `order_id`, `qty`, `state (active|fulfilled|expired|cancelled)`, `expires_at`.

- Creating a reservation: `UPDATE stock_balance SET qty_reserved = qty_reserved + :qty WHERE lot_id = :id AND qty_on_hand - qty_reserved >= :qty RETURNING id`. If no row returns, insufficient available is reported as HTTP 409.
- Consumption at dispatch: the delivery posts a movement `DISPATCH_OUT` and flips reservation to `fulfilled` in the same transaction.
- A background job sweeps expired reservations and decrements `qty_reserved` — this is an *incremental decrement* with a matching negative reservation row, not a delete.

This guarantees **reservations never exceed available stock even under concurrency** — the `WHERE ... >= :qty` clause inside the `UPDATE` makes the check atomic with the write, and `FOR UPDATE` is not even required for the *reservation decrement/increment* itself (though we hold the row lock anyway to serialise with dispatch).

## Warehouse transfers

A transfer is a pair of movements `TRANSFER_OUT` (source warehouse) and `TRANSFER_IN` (destination warehouse), both in the same transaction. Intermediate state (`IN_TRANSIT`) is modelled as a **virtual location** (`warehouse_id = IN_TRANSIT`) so mass is never lost. Physical receiving at destination flips `IN_TRANSIT` to destination. This survives a crashed worker because the intent is durable in the ledger.

## Adjustments and quarantine

- **Adjustment:** requires a reason code, is itself a movement (`ADJUST_IN` / `ADJUST_OUT`), and posts a valuation change via Cost Accounting. Adjustment requires approval per workflow (D11) if beyond a configurable threshold.
- **Quarantine:** moving a quantity from `condition=good` to `condition=quarantine` is a pair of movements within the same lot group (`condition_change`). The quantity never leaves the system.

## Customer-owned, toll, and consignment

Same `stock_movement` ledger. `ownership` is a **column**, not a separate table. Ownership transfer (e.g., toll processing converts customer-owned paddy into mill-owned byproduct) is modelled as:

1. Consumption movement on the *customer-owned* lot.
2. Production conversion recorded in `lot_genealogy` linking consumed lot to produced lot.
3. Byproduct output emitted with `ownership=mill_owned`.

This yields correct balances per ownership slice without ever commingling financially.

## Bulk vs discrete

A single lot can be **bulk** (many tonnes, undifferentiated) or **discrete** (bagged, individually identifiable). This is a `lot.shape` attribute. Reservations, movements, and balances work identically. Discrete attributes (bag count, bag weight) are stored on the lot dimension record and updated via dedicated `bag_count_change` movements — never in place.

## What is forbidden

- Writing `stock_balance` directly from SQL in any module other than Inventory.
- Negative physical `qty_on_hand` under any condition. Enforced by `CHECK (qty_on_hand >= 0)` on `stock_balance` **plus** the movement trigger.
- Deleting or updating a `stock_movement`. Enforced by trigger.
- Modifying a lot’s ownership, stage, location, or condition in place — always as a pair of movements.

## Reconciliation

- **Nightly job** compares, per lot, `stock_balance.qty_on_hand` against `SUM(stock_movement.qty)`; discrepancies beyond tolerance are logged as `inventory_drift` alerts and reported to an admin.
- **On-demand recompute** endpoint (permission-gated) rebuilds a specific lot’s balance from movements and reports drift.
- **Mass balance** reconciliation across production is in D8.
