# D5 — Bounded-Context Specification

Legend: **Owns** = entities the context is authoritative for. **Reads** = foreign reference data, accessed via published query interfaces. **Publishes** = domain events emitted to the outbox. **Consumes** = events handled (idempotently). **Never modifies** = what this context must not write to directly.

---

## BC-01 IAM (Identity and Access)

- **Responsibility:** users, credentials, sessions, roles, permissions, MFA (deferred).
- **Owns:** `User`, `Role`, `Permission`, `RoleAssignment`, `Session`, `ApiKey`.
- **Reads:** Organisation (org_id), Branch (branch_id) — via Org and Admin query port.
- **Publishes:** `user.created`, `user.deactivated`, `role.changed`.
- **Consumes:** none.
- **Never modifies:** anything outside IAM.
- **Invariants:** password hashes use Argon2id; sessions are single-use per token rotation; permission denial is logged in `AuditLog`.
- **Public interface:** `AuthService`, `PermissionChecker`, `SessionStore` (ports).

## BC-02 Organisation and Administration

- **Responsibility:** tenants, branches, warehouses, cost centres, fiscal periods, system settings, feature flags.
- **Owns:** `Organisation`, `Branch`, `Warehouse`, `CostCenter`, `FiscalPeriod`, `SystemSetting`, `FeatureFlag`.
- **Publishes:** `branch.created`, `warehouse.created`, `fiscal_period.opened`, `fiscal_period.closed`.
- **Consumes:** none.
- **Never modifies:** ledgers or stock (only defines *containers* for them).
- **Invariants:** fiscal periods are closed via an immutable close event, not by deleting rows.
- **Public interface:** `OrgQuery`, `WarehouseQuery`, `FiscalPeriodQuery`.

## BC-03 Master Data

- **Responsibility:** parties, products, variants, UoMs, tax rules, category taxonomy.
- **Owns:** `Party`, `PartyRole`, `PartyAddress`, `Product`, `ProductVariant`, `UnitOfMeasure`, `TaxRule`, `TaxCategory`, `CategoryNode`.
- **Publishes:** `party.created`, `party.updated`, `product.created`, `product_variant.updated`, `tax_rule.published`.
- **Consumes:** none.
- **Never modifies:** balances, journals, stock — those belong to downstream contexts that *reference* master data by ID.
- **Invariants:** a `Party` may hold multiple roles concurrently (customer plus supplier plus toll-owner). A `ProductVariant` requires an immutable `code` for cross-module references.
- **Public interface:** `PartyQuery`, `ProductQuery`, `TaxRuleQuery`.

## BC-04 Procurement

- **Responsibility:** purchase contracts, purchase orders (optional), purchase receipts, supplier settlement coordination.
- **Owns:** `PurchaseContract`, `PurchaseReceipt`, `PurchaseReceiptLine`, `SupplierSettlement`.
- **Publishes:** `purchase_receipt.submitted`, `purchase_receipt.cancelled`, `purchase_contract.amended`.
- **Consumes:** `quality_inspection.completed`, `weighbridge_ticket.finalized`.
- **Never modifies:** inventory balances (delegates to Inventory via `InventoryPort.receive()`), journals (delegates to Financial Accounting via `PostingPort`).
- **Invariants:** a PurchaseReceipt requires at least one QC reference; receipt quantities are derived from weighbridge net weights minus QC deductions.
- **Public interface:** `ProcurementService`, `PurchaseReceiptQuery`.

## BC-05 Weighbridge and Quality Control

- **Responsibility:** weighbridge tickets, gross/tare/net capture, moisture and impurity measurements, katoti proposals (not final), quality inspection records.
- **Owns:** `WeighbridgeTicket`, `WeighbridgeReading`, `QualityInspection`, `QualityParameter`, `QualityResult`, `DeductionProposal`.
- **Publishes:** `weighbridge_ticket.finalized`, `quality_inspection.completed`.
- **Consumes:** none.
- **Never modifies:** inventory, journals, or commercial deductions (only *proposes* them). Final commercial deductions are applied by Procurement.
- **Invariants:** gross/tare/net arithmetic is enforced; QC parameter definitions come from Master Data; deductions are stored line-by-line (never collapsed into one number).
- **Public interface:** `WeighbridgeService`, `QCService`, `DeductionQuery`.

## BC-06 Inventory and Warehousing

- **Responsibility:** lots, stock movements (immutable), balances (materialised), reservations, transfers, adjustments, quarantine, ownership tracking, process-stage tracking.
- **Owns:** `InventoryLot`, `LotDimension`, `StockMovement`, `StockBalance`, `StockReservation`, `WarehouseTransfer`, `StockAdjustment`.
- **Publishes:** `lot.created`, `stock.moved`, `stock.reserved`, `stock.available_changed`, `stock.adjusted`.
- **Consumes:** none of its own events; consumes `purchase_receipt.submitted`, `production_output.emitted`, `delivery.dispatched`, `sales_return.received` via its **application service** (not the worker) so movements stay atomic with the source transaction.
- **Never modifies:** journals (delegates valuation postings to Cost Accounting and Financial Accounting), master data.
- **Invariants:** see D7. Key ones: no negative physical stock; reservation never exceeds available; ownership is orthogonal to location.
- **Public interface:** `InventoryPort.issue/receive/reserve/transfer/adjust`, `StockQuery`.

## BC-07 Production and Processing

- **Responsibility:** production batches, stage operations (drying, parboiling, milling, polishing, grading, packaging), lot genealogy, mass balance per stage, rework.
- **Owns:** `ProductionBatch`, `ProductionStage`, `MillingOperation`, `StageInput`, `StageOutput`, `LotGenealogy`, `MassBalanceRecord`.
- **Publishes:** `production_started`, `production_input_consumed`, `production_output.emitted`, `production_completed`, `mass_balance.variance_detected`.
- **Consumes:** none.
- **Never modifies:** inventory balances (calls `InventoryPort` inside the same transaction), costing (publishes to Cost Accounting), journals directly.
- **Invariants:** per-stage mass balance must be within configurable tolerance (see D8); a lot consumed by a stage must exist in Inventory and be owned as declared; outputs must reference a producible variant.
- **Public interface:** `ProductionService`, `GenealogyQuery`.

## BC-08 Cost Accounting

- **Responsibility:** joint-product costing, byproduct valuation, overhead absorption rules, WIP valuation, inventory costing methods (weighted average as default; FIFO per-lot override supported).
- **Owns:** `CostModel`, `CostLayer`, `CostAllocation`, `OverheadAbsorptionRun`, `WIPValuation`.
- **Publishes:** `valuation.updated`, `overhead_absorbed`.
- **Consumes:** `production_output.emitted`, `stock.moved`, `purchase_receipt.submitted`.
- **Never modifies:** inventory quantities. Cost Accounting updates *valuation* dimensions only.
- **Invariants:** valuation never claims a physical quantity; the sum of layer values equals balance value; byproduct credit ratios are configurable per product.
- **Public interface:** `CostingPort`, `ValuationQuery`.

## BC-09 Sales and Distribution

- **Responsibility:** orders, deliveries, dispatch, returns, price lists, sales settlements.
- **Owns:** `SalesOrder`, `SalesOrderLine`, `Delivery`, `DeliveryLine`, `SalesReturn`, `PriceList`.
- **Publishes:** `sales_order.confirmed`, `delivery.dispatched`, `sales_return.received`.
- **Consumes:** `stock.available_changed` (for availability read model only).
- **Never modifies:** inventory balances directly (delegates via `InventoryPort`), journals directly (`PostingPort`).
- **Invariants:** delivery quantity ≤ reserved quantity; dispatch requires stock physically present at source warehouse.
- **Public interface:** `SalesService`, `DeliveryService`.

## BC-10 Financial Accounting

- **Responsibility:** chart of accounts, journal entries, AP, AR, supplier and customer advances, bank and cash accounts, period posting, financial reporting feeds.
- **Owns:** `LedgerAccount`, `JournalEntry`, `JournalLine`, `PostingRule`, `AccountingPeriodState`, `BankAccount`, `CashAccount`, `AdvanceAccount` (specialised LedgerAccount rows), `VoucherSeries`.
- **Publishes:** `journal.posted`, `journal.reversed`, `period.closed`.
- **Consumes:** nothing transactional (it *is* the final consumer via `PostingPort` — synchronous, in the same DB transaction as the source document).
- **Never modifies:** operational documents. Financial Accounting must not edit stock or production.
- **Invariants:** every posted JournalEntry balances (sum debit equals sum credit) at commit time; posted entries are immutable; reversals are explicit compensating entries; period close blocks further postings into that period.
- **Public interface:** `PostingPort.post(entrySpec)`, `LedgerQuery`, `TrialBalanceQuery`.

## BC-11 Tax and Compliance

- **Responsibility:** tax rules data, withholding classification, statutory filing preparation (currently local only).
- **Owns:** `WithholdingRule`, `FilingRun`, `FilingOutput`.
- **Publishes:** `filing.generated`.
- **Consumes:** `journal.posted` (to accumulate filing data), `purchase_receipt.submitted`.
- **Never modifies:** journals directly (creates vouchers only via `PostingPort` for adjustment entries). Filing runs are read and report generation.
- **Invariants:** rules are effective-dated; no rule change rewrites past filings.
- **NOTE:** current Pakistani tax law is **not** declared here as fact. See D15.

## BC-12 Reporting and Analytics

- **Responsibility:** read-only projections — stock position, production yield, valuation, trial balance, P&L, balance sheet, cash flow, tax summary, dashboards.
- **Owns:** materialised views, read-model tables (`mv_stock_position`, `mv_production_yield`, `mv_valuation`), export jobs.
- **Publishes:** none.
- **Consumes:** `journal.posted`, `stock.moved`, `production_completed` — but **only** to refresh read models; it is not a source of truth.
- **Never modifies:** any write table.
- **Invariants:** a read model can be rebuilt from the ledgers; every reported number must be reproducible from a ledger query.
- **Public interface:** `ReportQuery` (read-only), export endpoints.

## BC-13 Document Management

- **Responsibility:** attachments (photos, scanned tickets), generated PDFs, retention, access control per document.
- **Owns:** `Document`, `DocumentVersion`, `DocumentLink`, `RetentionPolicy`.
- **Publishes:** `document.attached`.
- **Consumes:** none.
- **Never modifies:** domain records.
- **Invariants:** documents are content-hashed; deletion is soft (retained for legal retention); links are polymorphic but constrained to known owning entity types.

## BC-14 Notifications and Workflow

- **Responsibility:** approval chains (high-value payments, manual adjustments), notifications, escalation, activity feeds.
- **Owns:** `WorkflowDefinition`, `WorkflowInstance`, `ApprovalTask`, `Notification`, `NotificationChannel`.
- **Publishes:** `workflow.completed`, `workflow.rejected`, `notification.sent`.
- **Consumes:** any `*.submitted` event that requires approval.
- **Never modifies:** the underlying document. Approval only records a state transition; the owning module performs it upon consuming `workflow.completed`.
- **Invariants:** workflow definitions are versioned; existing instances pin their version.
- **Public interface:** `WorkflowPort.start/approve/reject`.

---

## Ownership conflict resolutions

| Conflict | Resolution |
|---|---|
| Who owns purchase receipt quantities — Procurement or Inventory? | Inventory is authoritative for *stock*; Procurement is authoritative for *the commercial document*. Procurement calls `InventoryPort.receive(...)` inside its own transaction. |
| Who applies moisture and katoti deductions — QC or Procurement? | QC **measures and proposes**; Procurement **applies** a final commercial decision on the purchase receipt. |
| Who values stock — Inventory or Cost Accounting? | Inventory owns quantity; Cost Accounting owns valuation layers. Balance carries both, updated transactionally by the two contexts via explicit ports. |
| Who journals a stock movement — Inventory or Financial Accounting? | Inventory calls `PostingPort.post(...)` (synchronous, same transaction) with a well-formed entry spec. Financial Accounting never reads stock tables. |
| Who owns ProductionBatch outputs — Production or Inventory? | Production owns the batch; outputs are emitted to Inventory via `InventoryPort.receive` in the same transaction. |
