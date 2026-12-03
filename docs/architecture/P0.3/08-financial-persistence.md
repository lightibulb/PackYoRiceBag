# D8. Financial Persistence Architecture

## General ledger model
finance.ledger_account (COA hierarchy, type, posting flags, system-only control accounts).
finance.journal_entry (org, branch, date, fiscal_period, source module/doc/kind, idempotency key,
status, reversal link). finance.journal_line (account, debit, credit, party, cost center, branch).
finance.fiscal_period (status per org + module close flags). finance.cost_center.
finance.party_account (AP/AR subledgers tied to GL control). finance.payment + payment_allocation.
Source documents remain in owning modules; finance stores source refs, not operational data.

## Journal lifecycle
Draft -> Submitted -> Posted -> (Reversed via linked contra-entry). Posted entries immutable.
Corrections = reversal entry (mirrored lines, same dimensions, linked) + fresh correct entry.
No edit/delete endpoint for posted journals ever.

## Double-entry enforcement (P0.1 ADR-008)
An ordinary CHECK cannot inspect/aggregate multiple rows in another table. Enforcement layers:
1. Application: JournalEntry aggregate validates SUM(debit)=SUM(credit) before flush.
2. Database: deferrable constraint trigger (AFTER INSERT/UPDATE on journal_line, DEFERRABLE INITIALLY
   DEFERRED) verifying per-entry totals at COMMIT [V: PG CREATE CONSTRAINT TRIGGER].
3. Immutability trigger rejects UPDATE/DELETE on posted lines.
4. Unique (source_module, source_doc_id, posting_kind) prevents duplicate postings.
5. Fiscal period row locked during posting (FOR SHARE) and close (FOR UPDATE); status re-checked after lock.
[T] Trigger overhead at volume must be benchmarked; proof tests are a release gate.

## Atomic posting
Posting command: validate balance + open period + permissions/SoD -> write entry + lines + subledger
effects + document posted-state + outbox in ONE transaction. Operational modules never insert journal
lines; finance never changes operational business data.

## Inventory-GL integration
| Operation | Inventory effect | Costing effect | GL effect |
|---|---|---|---|
| receipt | lot + movement + balance | valuation layer | Dr inventory / Cr AP or advance |
| issue/delivery | movement + balance | layer consume | Dr COGS / Cr inventory |
| WIP transfer | movement to WIP location | WIP value | Dr WIP / Cr inventory |
| production completion | WIP consume + outputs | joint cost allocation | Dr FG/WIP / Cr WIP; abnormal loss expense |
| FG valuation | output lots | layers | Dr FG / Cr WIP |
| COGS | delivery issue | layer consume | Dr COGS / Cr inventory |
| adjustment | compensating movement | value adjustment | Dr/Cr inventory vs adjustment account |
| byproduct | output lot | NRV credit policy | per PostingRule |
| reversal | compensating movement | reversal layer | mirrored entry linked |

Prevent double posting: unique source ref + idempotency + inbox dedup. Reconciliation: SUM(valuation
layers per control account) == GL control balance; AP/AR subledgers == control; nightly job, zero drift.

## Historical valuation and backdated operations
Initial cost formula: moving weighted average (AVCO) per configured valuation scope; FIFO and specific
identification deferred (policy column reserved). Backdated receipts/issues: never rewrite posted
history. If target period closed -> reject or privileged audited reopen. If open and affects already
posted issues -> create adjustment layers + differential journals in current open period with audit
trail; no silent AVCO recalculation. Late supplier invoices -> cost adjustment document, not restatement.
Cost adjustments preserve original layers; new layers carry policy version. [O] Accountant validation
required for AVCO backdating/recalculation policy before implementation.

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
