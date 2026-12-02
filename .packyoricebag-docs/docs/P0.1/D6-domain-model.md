# D6 — Conceptual Domain Model

Conceptual, not SQL. Multiplicities shown. Aggregates grouped; aggregate roots bolded.

~~~mermaid
erDiagram
  ORGANISATION ||--o{ BRANCH : has
  BRANCH ||--o{ WAREHOUSE : hosts
  WAREHOUSE ||--o{ STOCK_MOVEMENT : logs
  ORGANISATION ||--o{ COST_CENTER : owns
  ORGANISATION ||--o{ FISCAL_PERIOD : defines
  ORGANISATION ||--o{ LEDGER_ACCOUNT : owns

  PARTY ||--o{ PARTY_ROLE : plays
  PARTY ||--o{ PURCHASE_CONTRACT : buyer_or_seller
  PARTY ||--o{ SALES_ORDER : customer
  PARTY ||--o{ PAYMENT : party
  PARTY ||--o{ ADVANCE : advances

  PRODUCT ||--o{ PRODUCT_VARIANT : variants
  PRODUCT_VARIANT ||--o{ STOCK_MOVEMENT : refers
  PRODUCT_VARIANT ||--o{ PRODUCTION_STAGE_OUTPUT : yields

  PURCHASE_CONTRACT ||--o{ PURCHASE_RECEIPT : instantiates
  WEIGHBRIDGE_TICKET ||--|| QUALITY_INSPECTION : evaluated_by
  WEIGHBRIDGE_TICKET ||--o| PURCHASE_RECEIPT : feeds
  PURCHASE_RECEIPT ||--o{ INVENTORY_LOT : creates
  PURCHASE_RECEIPT ||--o| JOURNAL_ENTRY : posts

  INVENTORY_LOT ||--o{ STOCK_MOVEMENT : ledger
  INVENTORY_LOT ||--o{ LOT_DIMENSION : has
  INVENTORY_LOT ||--|| STOCK_BALANCE : balance
  STOCK_MOVEMENT ||--o| STOCK_RESERVATION : consumes

  PRODUCTION_BATCH ||--o{ PRODUCTION_STAGE : contains
  PRODUCTION_STAGE ||--o{ STAGE_INPUT : consumes
  PRODUCTION_STAGE ||--o{ STAGE_OUTPUT : produces
  STAGE_INPUT }o--|| INVENTORY_LOT : references
  STAGE_OUTPUT }o--|| INVENTORY_LOT : creates
  PRODUCTION_BATCH ||--o{ LOT_GENEALOGY : traces
  PRODUCTION_BATCH ||--o| JOURNAL_ENTRY : posts

  SALES_ORDER ||--o{ SALES_ORDER_LINE : lines
  SALES_ORDER ||--o{ DELIVERY : delivers
  DELIVERY ||--o{ DELIVERY_LINE : lines
  DELIVERY_LINE }o--|| INVENTORY_LOT : ships
  DELIVERY ||--o| JOURNAL_ENTRY : posts
  SALES_INVOICE }o--|| SALES_ORDER : bills
  SALES_RETURN ||--o| JOURNAL_ENTRY : posts

  JOURNAL_ENTRY ||--o{ JOURNAL_LINE : contains
  JOURNAL_LINE }o--|| LEDGER_ACCOUNT : posts_to
  JOURNAL_ENTRY ||--o| FISCAL_PERIOD : in
  JOURNAL_ENTRY }o--o{ COST_CENTER : dimension

  PAYMENT }o--|| PARTY : pays
  PAYMENT ||--o| JOURNAL_ENTRY : posts
  ADVANCE }o--|| PARTY : for
  ADVANCE ||--o| JOURNAL_ENTRY : posts
~~~

## Aggregate map

| Aggregate root | Members | Key invariants |
|---|---|---|
| **Party** | PartyRole, addresses | roles are additive, not exclusive |
| **Product / ProductVariant** | variants, UoM | variant code immutable |
| **PurchaseContract** | lines | price basis recorded; contract total computed |
| **PurchaseReceipt** | lines, deduction lines | qty derived from ticket plus QC; deductions stored per-category |
| **WeighbridgeTicket** | readings | net = gross minus tare; no negative weights |
| **QualityInspection** | results | parameters must exist in Master Data |
| **InventoryLot** | dimensions | ownership, stage, condition, location are all dimensions |
| **StockMovement** | — | append-only; sign convention fixed per movement type |
| **StockBalance** | — | derived from movements; updated atomically |
| **StockReservation** | — | ≤ available for lot at reservation time |
| **ProductionBatch** | stages, genealogy | inputs consumed and outputs emitted within same transaction |
| **SalesOrder** | lines | qty ≤ available (soft); no hard reservation until dispatch |
| **Delivery** | lines | qty ≤ reserved; dispatch consumes reservation |
| **SalesInvoice** | lines | totals derived from deliveries and price |
| **JournalEntry** | lines | balanced at commit |
| **Payment** | allocations | sum(allocations) ≤ payment amount |
| **Advance** | — | one-sided until applied |

## Aggregate boundary decisions

- **Party and PartyRole** — same aggregate. Roles are additive (`is_supplier`, `is_customer`, `is_toll_owner`). Cross-role change does not require a second aggregate.
- **Product and ProductVariant** — Product is the aggregate root; variants are entities inside it.
- **WeighbridgeTicket and QualityInspection** — QC belongs to the ticket’s aggregate because they are created together at receiving. QC results may be amended by a supervisor; the aggregate records revisions rather than mutating.
- **PurchaseContract and PurchaseReceipt** — separate aggregates. Receipts reference the contract; they are not loaded into memory with it.
- **InventoryLot and StockMovement** — Lot is the aggregate root; movements are **append-only** entries within the lot’s stream. Lot itself carries the balance summary row but the *source of truth is the movement ledger* (see D7).
- **ProductionBatch, stages, genealogy** — one aggregate; stages are entities inside the batch. Outputs reference lots created in Inventory but are not part of the batch aggregate — creation is a transaction-level side effect via `InventoryPort`.
- **JournalEntry and JournalLine** — one aggregate. Lines are entities; balance is enforced at commit.
- **SalesOrder, Delivery, Invoice** — three aggregates. Delivery points to order; invoice points to deliveries.

## Lifecycle states (canonical)

**PurchaseReceipt:** `draft -> submitted -> posted -> (reversed)`
**ProductionBatch:** `draft -> in_progress -> completed -> (reversed)`
**Delivery:** `draft -> dispatched -> (returned | closed)`
**JournalEntry:** `draft -> submitted -> posted -> (reversed)`
**SalesInvoice:** `draft -> issued -> (paid | cancelled)`

See D11 for the state-machine contract.
