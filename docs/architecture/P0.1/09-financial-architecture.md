# D9. Financial Accounting Architecture

## Structure [R]
- **LedgerAccount**: hierarchical COA; type (asset/liability/equity/income/expense); flags:
  manual-posting allowed vs system-only control accounts; currency; active range.
- **JournalEntry** (header: org, branch, date, FiscalPeriod, source module + source document ref,
  posting kind, idempotency key, status, reversal link) with **JournalLine** entities (account,
  debit, credit — both ≥ 0, exactly one non-zero per line; party, cost center, branch dimensions;
  memo). Functional currency PKR; currency column present, FX engine deferred [O].
- **FiscalPeriod** per org with per-module close flags; **CostCenter** as accounting dimension.
- **PartyAccount** subledgers (AP per supplier role, AR per customer role) tied to GL control
  accounts; aging derived from open items.
- **Payment / PaymentAllocation / Advance**: advances are unallocated payment remainders with
  explicit advance type (supplier advance = asset; customer advance = liability); WHT event
  point on advances is tax-policy-driven [O — Pakistani timing/classification unresolved].
- **BankAccount / CashAccount**: GL accounts + operational metadata; reconciliation statements
  are documents.
- **Expense**: operational expense doc → journal via posting rules.

## Balance enforcement — realistic mechanism [V-mechanism, R-design]
A plain SQL CHECK constraint CANNOT validate Σ debits = Σ credits across multiple rows. Explicitly
rejected as a claim. Enforcement is layered:
1. Application: JournalEntry aggregate validates balance before flush (domain invariant).
2. Database: **deferrable constraint trigger** (AFTER INSERT/UPDATE on journal lines, DEFERRABLE
   INITIALLY DEFERRED) verifying per-entry totals at COMMIT — documented PostgreSQL capability [V].
   Row-level trigger overhead at volume is [A] → benchmark in proof tests.
3. Privileges: posted lines are never UPDATEd/DELETEd by application code; mutation attempts on
   posted entries rejected by trigger + service rules.
Proof tests for all three layers are mandatory before finance implementation is accepted (D14/17).

## Posting pipeline [R]
Operational document approved → owning module calls `finance.post(PostingRequest)` with a stable
source reference → PostingRule configuration resolves debit/credit accounts (account determination
by event type, variant valuation class, warehouse, party category, tax category) → finance builds
JournalEntry, validates balance + open period (period row locked, D10) + permissions/SoD → single
transaction writes entry, subledger effects, document posted-state, outbox events. Operational
modules NEVER insert journal rows; finance NEVER changes operational documents' business data.

## Lifecycle, reversals, immutability
Draft → Posted → (Reversed via linked contra-entry). Posted entries immutable. Corrections =
reversal entry (mirrored lines, same dimensions, linked) + fresh correct entry; both visible.
No "edit posted journal" endpoint will ever exist. Fiscal close: reconciliation prerequisites →
period row locked exclusively → status closed; reopening is a privileged, audited transition.

## Duplicate-posting prevention [R]
- Unique constraint on (source module, source document, posting kind) ⇒ a document cannot generate
  two journals of the same kind.
- Command idempotency keys (D10) ⇒ retries return the original result.
- Async consumers: inbox dedup table, unique event id inserted in the same transaction as effects.

## Control accounts and reconciliation
Inventory control accounts (per valuation class/warehouse), WIP accounts, AP/AR control, advances,
tax payable/receivable, COGS (perpetual at delivery), revenue at invoice. Nightly jobs compare:
Σ valuation layers ↔ inventory control; Σ party subledgers ↔ AP/AR control; report exceptions as
workflow tasks. Custody (toll/amanat/customer-owned) stock: quantity-tracked, off-balance memo
reporting; no asset recognition; exact statutory treatment [O].

## Statements
Trial balance, P&L, balance sheet from journal-line aggregate views; cash flow (indirect) derived;
tax reports from tax module records with configurable formats — no hardcoded FBR schemas [O].
