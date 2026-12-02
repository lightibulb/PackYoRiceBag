# D9 — Domain Logic Placement Guide

For each critical operation: the module and file that owns it, whether
the rule is *configurable* (data-driven, effective-dated) or an
*invariant* (mathematical or legal constraint implemented in code), and
how other modules interact with it.

| Operation | Owning module | Owning location | Rule type | Called by |
|---|---|---|---|---|
| Moisture measurement capture | weighbridge-qc | `domain/entities/quality-inspection.ts` | data | procurement (read), reporting |
| Moisture deduction calculation | weighbridge-qc | `domain/services/moisture-deduction.ts` | **configurable** (`MoisturePolicy`) | procurement |
| Impurity / foreign-matter deduction | weighbridge-qc | `domain/services/impurity-deduction.ts` | **configurable** (`DeductionPolicy`) | procurement |
| Commercial katoti proposal | weighbridge-qc | `domain/services/katoti-proposal.ts` | **configurable** (`DeductionPolicy` + per-party overrides) | procurement |
| Final commercial deduction applied | procurement | `application/commands/submit-purchase-receipt.ts` | per-receipt decision (user-approved, audited) | — |
| Bag tare deduction | weighbridge-qc | `domain/services/tare-deduction.ts` | **configurable** (`BagPolicy`) | procurement |
| Wet-weight vs dry-equivalent pricing basis | procurement | `domain/value-objects/price-basis.ts` + `domain/services/pricing-basis-resolver.ts` | **configurable** (`PurchaseContract.price_basis`) | — |
| Unit conversion (KG to TON, etc.) | master-data | `domain/services/unit-conversion-service.ts` | **configurable** (`UnitConversion` table) | any module via `UnitConversionQuery` port |
| Quantity arithmetic within a single unit | primitives + inventory | `packages/primitives/qty.ts` (arithmetic) + `inventory/domain/entities/inventory-lot.ts` (dimension handling) | **invariant** (no float, no implicit conversion) | any module |
| Inventory availability for a lot | inventory | `domain/services/availability-calculator.ts` | invariant | any module via `StockQuery` |
| Stock reservation | inventory | `application/commands/reserve-stock.ts` | invariant (never exceeds available; enforced by the atomic UPDATE in the repository) | sales, procurement, production |
| Inventory adjustments | inventory | `application/commands/adjust-stock.ts` | requires approval per threshold (`WorkflowPolicy`) | admin |
| Production mass balance | production | `domain/services/mass-balance.ts` | **configurable tolerance** (`YieldPolicy`) + invariant arithmetic | reporting |
| Yield calculation | production | `domain/services/yield.ts` | invariant arithmetic per stage + configurable expected band | reporting |
| Joint-product cost allocation | cost-accounting | `domain/services/cost-allocator.ts` | **configurable basis** (`CostModel`) | production completion flow, reporting |
| Byproduct NRV valuation | cost-accounting | `domain/services/byproduct-valuation.ts` | **configurable ratio or market-price reference** (`CostModel`) | cost-allocator |
| Overhead absorption | cost-accounting | `domain/services/overhead-absorber.ts` | **configurable basis** (`OverheadAbsorptionRule`) | cost-allocator |
| Abnormal loss classification | cost-accounting | `domain/services/loss-classifier.ts` | **configurable threshold** (`CostPolicy`) | cost-allocator |
| Journal entry construction from a PostingIntent | finance | `domain/policies/posting-rules.ts` (resolves intent + config to journal lines) | **configurable** (`PostingRule` table) | any module via `PostingPort` |
| Journal balance assertion | finance | deferred constraint trigger in migration + `domain/entities/journal-entry.ts` | **invariant** | — |
| Tax rate lookup | tax-compliance | `domain/services/tax-calculator.ts` | **configurable** (`TaxRule`) | finance, procurement, sales |
| Withholding classification | tax-compliance | `domain/services/withholding-classifier.ts` | **configurable** (`WithholdingRule`); values currently unvalidated — see P0.1 R-03 | finance |
| Fiscal period open/close | finance | `application/commands/open-period.ts`, `close-period.ts` | invariant (no draft posts, SERIALIZABLE) | admin |
| Permissions and roles | iam | `domain/services/permission-checker.ts` | **configurable** (role assignments) + invariant (known permission set) | HTTP middleware, application commands |
| Idempotency | shared (composition) + per-command storage | `apps/api/src/shared/` + `idempotency_key` table | invariant | HTTP |
| Idempotent document submit transitions | source module | `application/commands/submit-*.ts` | invariant (guarded UPDATE) | HTTP |

## Rules

- **Configurable rules** live in a policy object backed by an
  effective-dated table. The policy object is constructed from the table
  by the module that owns it and exposed to the caller through an
  application port. It must be cheap to change without redeploying.
- **Invariant rules** are pure functions or class methods inside
  `domain/`. They are unit-testable without a database.
- **The formula for a configurable rule is not itself configurable**
  unless explicitly stated (for example a moisture deduction curve shape
  is code; the parameters are data).
- **No module may re-implement a rule it does not own.** If procurement
  needs to compute a moisture deduction, it calls
  `weighbridge-qc`'s application port. It does not copy the formula.
- **Reports** may display values but never recalculate them. A report
  that displays "total moisture deduction" reads the stored deduction.
- **The frontend never implements any of these rules.** It renders what
  the backend returns.

## Where each rule's tests live

- Configurable rule tests: unit test on the policy object with fixture
  configurations, plus integration test proving the table is respected.
- Invariant tests: unit test on the pure function, plus (for critical
  invariants) property-based tests via fast-check and database constraint
  tests.

## Posting intents

The module that owns a document declares the accounting event as a
`PostingIntent` value object (for example
`PurchaseReceiptPostedIntent { amount, vendorId, productVariantId, warehouseId, ... }`).

The finance module resolves the intent to journal lines through
`PostingRule` records (mapping `intent_type` plus configuration to
`(account_code, debit_or_credit, amount)` lines). The source module does
not know account codes.

If a PostingRule cannot resolve an intent (missing configuration), the
source command fails with a `PostingRuleMissingError`, and the caller
sees a 422 with a clear message. Never post with a default account.

This refinement is documented as R-01 in D15.
