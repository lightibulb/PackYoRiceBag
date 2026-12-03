# D8. ERP Domain Invariant Test Catalogue

All coverage below is mandatory before the corresponding module is accepted. Policy-dependent tests
use EXPLICIT policy fixtures; no invented local practice [O].

## Procurement
Contract validation and tolerances; gross/tare/net arithmetic (net = gross - tare, gross >= tare);
duplicate weighbridge ticket detection; confirmed ticket immutability (supersede, not edit);
inspection parameter validation against catalog; moisture adjustment, impurity deduction, katoti,
quality penalty, bag tare tested as SEPARATE typed lines with quantity-effect vs value-effect
distinction; receipt reconciliation (net qty and payable derive from typed lines); supplier advance
handling and offset; partial receipts against contract; purchase returns; duplicate receipt
submission (idempotent). Never assert one universal moisture/katoti rule.

## Inventory
Receipt; issue; intra-warehouse transfer (atomic pairs); inter-branch dispatch/in-transit/receipt;
reservation and release (incl. expiry job); lot splitting and merging; ownership classification;
customer-owned, toll-processing, amanat, consignment stock (quantity tracked, NOT balance-sheet
valued); quarantine and damaged condition transitions; negative-stock prevention; balance
reconstruction from ledger; movement reconciliation; valuation vs GL control reconciliation.

Dimension independence test (explicit): a lot simultaneously physically in Warehouse A, owned by a
customer, at finished-goods stage, in good condition, reserved against a sales order — all five
facts coexist without contradictory transitions, and none of them mutates the others.

## Production
Multi-input; multi-output (head rice, broken, bran, husk, loss); multi-stage routes; input
consumption to WIP; output recording with genealogy; mass balance with explicit Decimal precision
and CONFIGURED tolerance; normal vs abnormal loss classification; rework loop; lot splitting/merging;
byproduct generation; completion; failed operation leaves valued WIP recoverable. No fixed
industry-wide yield percentage asserted anywhere.

## Costing
FIFO and specific identification tested ONLY if/when adopted (P0.3 DB-013 defers them; initial is
moving weighted average) — tests marked as policy-conditional, not universal. Joint-product
allocation (relative sales value and physical measure variants); byproduct NRV credit; normal
overhead absorption at configured normal capacity; abnormal loss expensed not inventoried; WIP and
finished-goods valuation; backdated receipt/issue behaviour (no silent rewrite; adjustment layers +
differential journals); cost adjustment; period closing effects.
Separate assertions for (a) mathematical correctness and (b) accounting treatment. A balanced
allocation is NOT proof the accounting policy is valid; IAS 2 interpretations remain [O] pending
accountant review and are labelled as assumption-based tests.

## Financial accounting
Journal creation; debit/credit balance (app AND deferred trigger); submission; posting; duplicate
posting prevention; reversal preserving original posted rows; correction as reversal + reissue;
closed-period restrictions; AP and AR subledgers; customer and supplier advances; cash/bank;
inventory control reconciliation; COGS at delivery; trial balance; P&L and balance sheet derivation.
Operational documents must never produce duplicate accounting effects (unique source ref + idempotency).

## Sales and dispatch
Sales order; allocation; reservation; dispatch; delivery; invoice generation (links deliveries);
partial delivery; customer advance offset; credit sale; sales return; returned-stock quarantine;
credit note; COGS recognition; duplicate dispatch prevention. Operational and financial lifecycle
boundaries asserted independently (delivery posts stock+COGS; invoice posts AR+revenue+tax).

## Organization and authorization
Authentication; role permissions (module:action); branch restrictions; org isolation; unauthorized
document access; unauthorized posting; separation of duties; administrative operations; background
worker authorization context (job carries org/branch; never runs unscoped).
Every permission tested BOTH permitted and prohibited. Frontend gating is never accepted as evidence.

<!-- P0F2-JOURNAL -->
## P0.F.2 journal-enforcement correction
Authoritative design: docs/architecture/P0.F.2/01-journal-enforcement-v2.md.
Prior line-only / four-trigger descriptions are superseded. Required coverage:
INSERT-as-posted, draft->posted without line mutation, empty journals, line
INSERT/UPDATE/DELETE, entry_id moves, entry DELETE, TRUNCATE, posted-column edits,
reversed immutability, historical closed-period entries, partial unique source
index, ENABLE ALWAYS triggers, entry-row FOR UPDATE lock, deferred COMMIT
validation, and the 26-scenario acceptance matrix. Tests are specified, not executed.
<!-- /P0F2-JOURNAL -->
