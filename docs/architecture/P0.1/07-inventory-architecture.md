# D7. Inventory Architecture

## Independent dimensions [V-domain, R-model]
| Dimension | Values (examples) | Owner | Change mechanism |
|---|---|---|---|
| Physical location | branch → warehouse → location (bin/bay/floor/WIP/in-transit) | inventory | movement lines |
| Ownership | owner = organization (mill-owned) OR a Party | inventory | immutable on lot; correction via typed adjustment doc |
| Custody class | owned, toll-in, amanat-in, consignment-in, customer-owned-finished | inventory | immutable on lot |
| Process stage | paddy, dried, conditioned, parboiled, brown, whitened, polished, graded, sortexed, packaged | inventory (set by production events) | production outputs / stage movements |
| Quality condition | unrestricted, quarantine, damaged, blocked | inventory | QualityHold / release documents |
| Reservation | derived encumbrance per balance key | inventory | StockReservation rows; NOT a physical state |
| Financial valuation | valuation layers (owned stock only) | costing | valuation records; NEVER a quantity mutation |

These are orthogonal. A quantity is simultaneously: at a location, owned by someone, at a stage,
in a condition, possibly reserved, possibly valued. No single "status" enum. Grade is a
ProductVariant attribute, not a condition.

## Stock key and authoritative records
StockBalance key = (location, variant, lot_id [nullable for commingled bulk], owner, custody,
stage, condition). Authoritative quantity truth = **append-only StockMovement ledger**.
StockBalance is a transactionally maintained derived aggregate (hybrid model):

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Ledger only (sum on read) | simplest truth; no drift possible | hot aggregations slow at scale; reservation checks need sums under lock | rejected as sole mechanism |
| Balance table only | fast | history editable ⇒ auditability lost | REJECTED outright |
| Hybrid: ledger + balance updated in same txn | fast reads; provable rebuild; lock target for concurrency | drift risk if code bypasses service | ADOPTED [R] with rebuild + reconciliation jobs |

Rules: balances only mutated by the inventory service inside the same transaction as the movement
insert; a nightly job recomputes balances from ledger into a shadow comparison and raises drift
alarms (tolerance ZERO); full rebuild procedure must exist and be tested. Movement rows are never
UPDATEd or DELETEd; corrections are compensating movements via StockAdjustment documents.

## Representation of required cases
| Case | Representation |
|---|---|
| Discrete lots | lot_id present in key; full traceability |
| Bulk / commingled | lot_id NULL balance keyed by remaining dimensions; contributing-lot set preserved via genealogy on inflow; traceability degrades to contributing-set (documented honestly) |
| Commingling policy | per warehouse+variant config: lot-segregated vs commingled; NEVER across different owner/custody/variant/stage/condition |
| Receipts | StockTransaction typed receipt (external source = supplier/production/return) |
| Issues | typed issue (external sink = customer/production/adjustment) |
| Warehouse transfer (intra) | one transaction, paired out/in lines, conservation invariant |
| Inter-branch transfer | two documents: dispatch → in-transit location → receipt; in-transit aging report detects stuck shipments |
| Reservations | rows against balance key with expiry; available = on_hand − reserved; release job |
| Damaged / quarantine | condition dimension change via QualityHold/release doc (quantity moves between condition keys, not deleted) |
| WIP | dedicated WIP locations per stage; stage start issues to WIP; completion consumes WIP |
| Finished goods | stage=packaged/graded etc.; valuation via costing |
| Customer-owned / toll / amanat | owner=Party + custody class; quantity tracked fully; NO balance-sheet valuation; memo/off-balance reporting only; legal accounting treatment [O] |

## Negative inventory
Hard rule [R]: issue/reservation commands fail on insufficient available quantity — never silently
negative. Physical discrepancies are resolved exclusively via approved StockAdjustment documents
(which may create negative-looking corrections only as explicit, audited entries). A per-warehouse
"allow negative" override is deliberately NOT built initially (Deferred; revisit only with field case).

## Concurrency protection (summary; full spec D10)
- Lock the StockBalance row `SELECT ... FOR UPDATE` (single-table PK/key lookup; create-if-missing
  via INSERT ON CONFLICT, then lock) [V: documented PG behaviour].
- Re-check business predicate AFTER lock acquisition (READ COMMITTED re-read semantics) [V].
- Multi-row commands lock keys in canonical sorted order (deadlock avoidance) [A: sufficiency must
  be proven by the concurrency test suite].
- Reservations and issues contend on the SAME balance row ⇒ serialized by construction.

## Reconciliation triangle [R]
1. Physical vs books: cycle counts (StockCount) → variance → approved adjustment; never silent edit.
2. Subledger vs GL: Σ valuation layers per control account == GL control account balance (nightly job).
3. Mass balance: per stage run, Σ in = Σ out + Σ loss ± tolerance; exceptions flagged for review.
Drift in any leg raises a workflow task; resolution is always a document, never an UPDATE.
