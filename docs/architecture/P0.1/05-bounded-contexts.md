# D5. Bounded-Context Specification

Write rule [R]: a module may INSERT/UPDATE/DELETE only tables in its own schema. Cross-module
reads allowed only through the owner's published service/query interface or designated read views.
Cross-module foreign keys are permitted for referential integrity (single DB) — they are not a
license to write. All cross-module writes inside one transaction go through the owner's
application service, orchestrated by the initiating command handler.

| Module | Responsibilities | Owns (authoritative) | Public interface (examples) | Depends on | Must NEVER modify | Key invariants |
|---|---|---|---|---|---|---|
| iam | Users, sessions, roles, permission grants, org/branch membership | User, Session, Role, Grant, Membership | authenticate; authorize(actor, permission, scope); list memberships | org | any business ledger | a grant is scoped to org+branch set; no user acts without membership |
| org | Organization, branches, employees, org settings | Organization, Branch, Employee | branch lookup; org calendar/timezone | — | stock, money | branch belongs to exactly one org |
| mdm | Parties and roles, products/variants, UoM, quality parameter catalog, bag types, vehicles | Party, PartyRole, Product, ProductVariant, UoM, QualityParameterDef, BagType, Vehicle | party/product resolution; UoM conversion factors | org | balances, journals | variant belongs to one product; a party may hold many roles; conversions are explicit factors, never guessed |
| procurement | Paddy purchase contracts, receipts, typed deductions, supplier bills, purchase price basis config | PurchaseContract, PurchaseReceipt, DeductionLine, PurchaseBill, DeductionPolicy, PriceBasisPolicy | submit/approve/post receipt; compute deductions; create bill | mdm, weighqc, inventory, costing, finance, tax | weighbridge measurements; stock rows directly; journal rows directly | net qty = gross − typed physical deductions; value deductions never change quantity; price basis (wet/dry/contract) is policy-driven [O] |
| weighqc | Physical measurement and quality evidence | WeighbridgeTicket, QualityInspection, InspectionResult | record/confirm ticket; record/approve inspection; provide measured parameters | mdm | commercial deductions; stock; money | confirmed ticket immutable; gross ≥ tare; results are measurements, not decisions |
| inventory | Custody of physical stock: warehouses/locations, lots, movement ledger, balances, reservations, transfers, adjustments, counts, condition holds | Warehouse, Location, InventoryLot, StockTransaction, StockMovement, StockBalance, StockReservation, InventoryTransfer, StockAdjustment, StockCount, QualityHold | receive; issue; transfer; reserve/release; adjust; hold/release condition; balance queries | mdm, org | valuation amounts; journals | ledger append-only; balance = Σ movements; no silent negative; ownership dimension immutable on a lot; toll/customer stock never commingled with mill stock |
| production | Physical conversion: batches, stage runs, inputs/outputs/losses, genealogy, routes, loss bands | ProductionBatch, StageRun, ProductionInput/Output/Loss, LotGenealogy, ProcessRoute, NormalLossBand | start stage (issue to WIP); complete stage (multi-output); record loss; genealogy query | inventory, mdm | money values; journals | Σ inputs = Σ outputs + Σ losses (± configured tolerance); every output links genealogy; abnormal loss flagged, never silently absorbed |
| costing | Financial valuation of stock and production | ValuationLayer, CostAllocation, BatchCostRecord, CostingPolicy, OverheadRate, WIP snapshot | value receipt; cost stage completion; value issue (COGS); revaluation adjustments | inventory, production, finance, mdm | physical quantities; genealogy | only owned stock carries balance-sheet value; every valuation references policy version; abnormal loss expensed, not inventoried |
| sales | Orders, dispatch, invoicing, returns, price lists | SalesOrder, Delivery, SalesInvoice, SalesReturn, PriceList | reserve stock; post delivery; invoice; credit note | mdm, inventory, costing, finance, tax | stock rows directly; journals directly | delivery cannot issue unreserved/insufficient stock per policy; invoice links deliveries; return links origin |
| finance | Double-entry GL, AP/AR subledgers, payments, advances, expenses, bank/cash, fiscal periods, cost centers, posting rules | LedgerAccount, JournalEntry/Line, FiscalPeriod, CostCenter, PartyAccount, Payment, PaymentAllocation, Advance, Expense, BankAccount, PostingRule | post(source event); reverse(entry); close period; party balance/aging | iam, org, mdm, tax | physical stock; production records | posted entry balanced & immutable; period must be open; control accounts reconcile to subledgers; SoD enforced |
| tax | Tax/WHT rule configuration and determination (NOT posting) | TaxRule, TaxTransaction, WHT classification config | determine_tax(document context, event point) | mdm | journals; document totals directly | rules are data, effective-dated; trigger point (advance/invoice/payment) configurable [O]; no hardcoded Pakistani rates |
| documents | Attachment metadata and storage port | FileObject, Attachment | attach(owner ref); fetch; retention policy | platform | business documents' state | content-addressed; attachment never alters posted document data |
| workflow | Approval routing policies, task inbox, notification dispatch | ApprovalPolicy, ApprovalTask, Notification | required approvals for(doc type, amount, branch); notify(event) | iam, org, platform | document state directly (owner module transitions after workflow confirms) | creator ≠ approver where policy demands; notifications carry no authority |
| reporting | Dashboards, operational/financial reports, exports | ReportDefinition, ReportRun, read views/materialized views | run report; refresh views | read-only across modules | ANY operational table | read-only; heavy queries isolated (D13) |
| platform | Audit, outbox, jobs, idempotency, number series, settings mechanism, shared VOs | AuditLog, OutboxMessage, Job, IdempotencyRecord, NumberSeries | audit(); emit(); enqueue(); claim idempotency; next number | — | business meaning of anything | audit append-only; outbox written in same txn as effects |

## Ownership conflict resolutions [R]
1. **Warehouse**: org owns Branch; inventory owns Warehouse/Location (storage is an inventory concept).
2. **Deductions**: weighqc supplies measurements; procurement owns typed commercial deduction
   computation; inventory executes quantity effects; finance posts value effects. One opaque
   "deduction" field is forbidden.
3. **Lot quality**: inspection results (weighqc) are evidence; current condition dimension
   (unrestricted/quarantine/damaged/blocked) is inventory state changed only by inventory documents.
4. **Party financial balance**: finance's PartyAccount is authoritative; procurement/sales never
   store running monetary balances, only document references.
5. **Production loss**: production classifies physical normal/abnormal; costing decides financial
   treatment via policy; finance posts. Three different decisions, three owners.
6. **CostCenter**: finance owns it (accounting dimension); org owns Branch (operational dimension).
7. **Approvals**: workflow owns routing policy and tasks; the document's owning module owns and
   executes the state transition.
8. **Reservations**: inventory owns them even when demanded by sales/production; demand modules
   hold references, never reservation rows.

## Additions beyond research candidates (traceability)
PurchaseBill (AP needs a supplier bill distinct from receipt), PartyAccount, ValuationLayer,
InventoryTransfer, StockAdjustment, StockCount, QualityHold, ApprovalPolicy, NumberSeries,
IdempotencyRecord. Research candidates Employee/Expense/CostCenter/FiscalPeriod retained with
owners assigned above. No candidate was discarded silently.
