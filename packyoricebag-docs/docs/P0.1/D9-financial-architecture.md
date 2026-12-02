# D9 — Financial Accounting Architecture

## Ledger model

- **Chart of accounts** — hierarchical (`parent_id` on `ledger_account`), typed (`asset | liability | equity | income | expense`), normal balance recorded.
- **Journal entry** — header (`journal_entry`): `id`, `organisation_id`, `fiscal_period_id`, `entry_date`, `voucher_type`, `voucher_series_id`, `reference_doc_type`, `reference_doc_id`, `state`, `created_by`, `posted_at`.
- **Journal line** — `journal_line`: `entry_id`, `line_no`, `account_id`, `cost_center_id (nullable)`, `debit numeric(20,6)`, `credit numeric(20,6)`, `narration`.

## Balancing enforcement

**Claim to avoid:** an ordinary SQL `CHECK` constraint **cannot** validate a multi-row sum. Both Postgres `CHECK` and `ASSERT` are row-local.

**Options considered:**

1. **Application validation inside the transaction** (compute sum of debits and sum of credits before commit). Necessary but insufficient — a rogue SQL path can bypass.
2. **Deferred constraint trigger** — a `CONSTRAINT TRIGGER` on `journal_entry` that fires `DEFERRABLE INITIALLY DEFERRED` and, at commit, recomputes `SUM(debit) = SUM(credit)`. This fires after all lines are inserted. **Recommended.**
3. **Summary column plus row trigger** — `journal_entry.total_debit` and `total_credit` updated by a trigger on line insert/delete/update, with `CHECK (total_debit = total_credit)` on the header, deferrable. Combined with option 2, this gives defence in depth.
4. **Custom operator** — `=` on a money type with a trigger. Over-engineering; rejected.

**Decision:** options 1 and 2 plus a **partial index** ensuring at least two lines per entry. Option 3 is added only if profiling shows the deferred trigger is a bottleneck.

## Immutability

Once a journal entry is `posted`:

- `UPDATE` on `journal_entry` and `journal_line` is refused by a `BEFORE UPDATE` trigger unless the update is a state change to `reversed` (with matching reversal entry linkage).
- `DELETE` is refused unconditionally.
- Corrections are made via a **reversal entry** (same lines, debit and credit swapped) referencing the original, plus a new correcting entry.

The same immutability applies to **posted** PurchaseReceipts, Deliveries, ProductionBatches, Payments, and Invoices.

## Operational to financial integration

Every business module that must post accounting generates a **`PostingSpec`** (a well-formed entry proposal) and calls `PostingPort.post(spec)` **synchronously, within the same database transaction as the source document**.

`PostingSpec` contains:

- Voucher type and date.
- Reference (document type plus id) — used for idempotent posting: a unique index `(voucher_type, reference_doc_type, reference_doc_id, reversal_of_id)` on `journal_entry` prevents double posting.
- Lines: `account_code`, `debit` and `credit`, cost centre, narration.
- Optional pre-balanced check (asserted again by the deferred trigger).

**Posting does not go through the outbox for posting itself** — that would break atomicity. It *does* emit `journal.posted` to the outbox **after** the entry is posted, for reporting, notification, and filing.

This makes the flow: `source transaction { write document + write journal + write outbox event } commit`.

## Duplicate posting prevention

- Unique index on `(voucher_type, reference_doc_type, reference_doc_id, COALESCE(reversal_of_id, 0))`.
- Application idempotency key (D11) on the API endpoint.
- If a source document is edited after posting is attempted but before commit (should not happen — the document is `submitted` at that point), the transaction rolls back and the operator retries — the unique index ensures at most one journal per reference.

## AP, AR, Advances

- **AP** — supplier invoices create `accounts_payable` rows derived from posted `journal_line`s against accounts of type `liability`. Payments decrement AP via a payment entry that hits AP and cash/bank.
- **AR** — analogous for customers.
- **Supplier advance** — payment before receipt: a distinct `Advance` document posts to Supplier Advances (asset-like contra payable). Applied at receipt (deducted from AP).
- **Customer advance** — mirror.
- **Advances are first-class documents**, not just journal entries — they carry allocations and are reconciled.

## Period close

- `FiscalPeriod` has states `open -> closing -> closed -> reopened (exceptional)`.
- A `POST /periods/:id/close` operation runs in a SERIALIZABLE transaction: verifies no drafts in the period, computes trial balance snapshot, marks the period `closed`.
- Posting into a `closing` period is refused at the API and by a `BEFORE INSERT` trigger on `journal_entry` — belt and braces.
- Reopening a closed period requires an additional audit event and, per configuration, may forbid it altogether.

## Chart of accounts initialisation

A default chart template is loaded on new organisation creation (asset/liability/equity/income/expense with standard rice-mill accounts: paddy stock, WIP, finished goods, byproduct, COGS, payroll, utilities, etc.). The accountant can add or rename accounts but must not delete accounts that have postings.

## Reporting

Standard financial reports (trial balance, P&L, balance sheet, cash flow) are generated from the ledger via materialised views refreshed by Reporting. See D12. The ledger remains the only source of truth; reports are derivatives and must reconcile to the trial balance at refresh time.
