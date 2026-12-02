# D6. Conceptual Domain Model

Conceptual only — NOT a SQL schema. Cardinalities are domain intent; physical design happens in a
later phase under these constraints.

```mermaid
erDiagram
  ORGANIZATION ||--o{ BRANCH : has
  BRANCH ||--o{ WAREHOUSE : contains
  WAREHOUSE ||--o{ LOCATION : contains
  PARTY ||--o{ PARTY_ROLE : holds
  PRODUCT ||--o{ PRODUCT_VARIANT : offers
  PARTY ||--o{ PURCHASE_CONTRACT : supplies
  PURCHASE_CONTRACT ||--o{ PURCHASE_RECEIPT : fulfils
  WEIGHBRIDGE_TICKET |o--o{ QUALITY_INSPECTION : evidenced_by
  PURCHASE_RECEIPT }o--|| WEIGHBRIDGE_TICKET : references
  PURCHASE_RECEIPT ||--o{ DEDUCTION_LINE : itemizes
  PURCHASE_RECEIPT ||--o{ PURCHASE_BILL : billed_via
  PURCHASE_RECEIPT ||--o{ INVENTORY_LOT : creates
  PRODUCT_VARIANT ||--o{ INVENTORY_LOT : classifies
  STOCK_TRANSACTION ||--|{ STOCK_MOVEMENT : contains
  INVENTORY_LOT ||--o{ STOCK_MOVEMENT : traced_by
  STOCK_BALANCE ||--o{ STOCK_RESERVATION : encumbered_by
  INVENTORY_LOT ||--o{ STOCK_BALANCE : quantified_in
  PRODUCTION_BATCH ||--|{ STAGE_RUN : comprises
  STAGE_RUN ||--o{ PRODUCTION_INPUT : consumes
  STAGE_RUN ||--o{ PRODUCTION_OUTPUT : yields
  STAGE_RUN ||--o{ PRODUCTION_LOSS : records
  INVENTORY_LOT ||--o{ PRODUCTION_INPUT : feeds
  INVENTORY_LOT ||--o{ PRODUCTION_OUTPUT : produces
  INVENTORY_LOT ||--o{ LOT_GENEALOGY : contributes_to
  LOT_GENEALOGY }o--|| INVENTORY_LOT : results_in
  PARTY ||--o{ SALES_ORDER : places
  SALES_ORDER ||--o{ DELIVERY : fulfilled_by
  DELIVERY }o--o{ SALES_INVOICE : billed_by
  SALES_INVOICE ||--o{ SALES_RETURN : credited_by
  JOURNAL_ENTRY ||--|{ JOURNAL_LINE : contains
  LEDGER_ACCOUNT ||--o{ JOURNAL_LINE : posted_to
  FISCAL_PERIOD ||--o{ JOURNAL_ENTRY : governs
  PARTY ||--o{ PARTY_ACCOUNT : balances_in
  LEDGER_ACCOUNT ||--o{ PARTY_ACCOUNT : controlled_by
  PARTY ||--o{ PAYMENT : settles_with
  PAYMENT ||--o{ PAYMENT_ALLOCATION : applied_via
  SALES_INVOICE ||--o{ PAYMENT_ALLOCATION : cleared_by
  PURCHASE_BILL ||--o{ PAYMENT_ALLOCATION : cleared_by
  INVENTORY_LOT ||--o{ VALUATION_LAYER : valued_by
  STAGE_RUN ||--o{ VALUATION_LAYER : costed_by
  TAX_RULE ||--o{ TAX_TRANSACTION : determines
  JOURNAL_ENTRY ||--o{ TAX_TRANSACTION : posts
```

## Aggregates and roots [R]
| Aggregate root | Contains / VOs | Core invariants | Notes |
|---|---|---|---|
| Party | PartyRole collection; contact VOs | roles unique per type+context | financial balance NOT here (finance.PartyAccount) |
| Product | ProductVariant entities; UoM VO | variant identity stable once referenced | grade/length/pack size are variant attributes, not inventory "condition" |
| PurchaseContract | terms, PriceBasisPolicy ref, DeductionPolicy ref, tolerances | receipts cannot exceed contract tolerance without approval flag | price basis wet/dry/contract [O] — policy object |
| PurchaseReceipt | typed DeductionLine VOs (moisture, impurity, katoti, quality penalty, tare/bardana), receipt lines | each deduction typed with basis, rate, effect kind (quantity vs value); net quantities derivable | references ticket + inspections; never edits them |
| WeighbridgeTicket | weight VOs, vehicle, direction, capture metadata | confirmed ⇒ immutable; gross ≥ tare; net = gross − tare | void = supersede with linked replacement, never delete |
| QualityInspection | InspectionResult VOs per parameter | parameters from catalog; results immutable after approval | may reference ticket or lot |
| InventoryLot | identity, variant, Ownership VO (owner party or org), custody class, origin refs | ownership/custody immutable after creation; quantity NOT stored here | quantity truth = ledger/balance |
| StockTransaction | StockMovement lines (signed qty, full dimension tuple, location) | transfer lines conserve quantity per dimension; append-only | root for atomic stock changes |
| StockReservation | demand ref, qty, expiry, balance key | Σ active reservations ≤ on-hand for key; release on expiry/fulfilment | encumbrance, not physical state |
| ProductionBatch | StageRun entities; route ref | stage order per route (rework loops allowed explicitly) | batch may span days; WIP holds value between documents |
| StageRun | inputs, outputs, losses (typed), genealogy edges | mass balance ± tolerance; ≥1 input AND ≥1 output overall; multi/multi supported | physical only; no money fields |
| SalesOrder / Delivery / SalesInvoice / SalesReturn | lines, refs, status | delivery issues via inventory service; invoice links ≥1 delivery; return links origin invoice/delivery | separate roots, separate lifecycles — not one mega-aggregate |
| JournalEntry | JournalLine entities (account, debit/credit, party, branch, cost center) | Σ debit = Σ credit before posted; posted ⇒ immutable; reversal links original | balance enforced app + DB deferred trigger (D9) |
| LedgerAccount | COA hierarchy, posting flags | system-only control accounts reject manual lines | tree, no cycles |
| FiscalPeriod | status per org (+module close) | posted entries only in open period | close is a locked transition (D10) |
| Payment | PaymentAllocation entities | allocations ≤ amount; advance = unallocated remainder, typed | supplier/customer advances are subledger states, not magic accounts |

## Value objects (platform-shared)
Money (Decimal, currency; PKR default; NEVER float), Quantity (Decimal + UoM; kg 3dp [A]),
Ownership (owner + custody class), StockDimensionTuple, DeductionLine, WeightSet, PostingRef,
DateRange. Precision/rounding policy is configuration (rounding mode, scale per UoM) [R].

## Atomic vs independent operations [R]
Atomic (single DB transaction, orchestrated across module services):
- Receipt posting: receipt state + lot creation + movements/balances + valuation + AP journal + outbox.
- Delivery posting: reservation consume + issue movements + COGS valuation + journal + outbox.
- Invoice posting: AR/revenue/tax journal + party subledger + document state + outbox.
- Stage completion: WIP consumption + output lots/movements + genealogy + costing + WIP/FG journal.
- Payment posting: allocations + party accounts + bank/cash journal (+ tax per trigger policy).
- Journal posting: balance validation + period check + entry + subledger effects.

Independent / asynchronous (outbox → worker): notifications, PDF/CSV exports, materialized view
refresh, scheduled reconciliations, retention jobs, report runs. None of these may be prerequisites
for stock or money correctness.
