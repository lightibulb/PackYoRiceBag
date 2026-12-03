# P0.F.2 Authoritative Journal-Balance Enforcement (supersedes P0.F.1 Task B)

Refines P0.1 ADR-008 / P0.3 ADR-DB-008. Accepted status preserved.
Constraint triggers must be AFTER ROW triggers on plain tables, fired at statement
end or transaction end [[11]]. This design uses that semantics explicitly.

## Threat model
Guarantee holds for non-superuser runtime roles with triggers ENABLE ALWAYS.
Superuser can disable triggers; mitigate by least privilege, no ALTER on tables for
runtime roles, and audit. TRUNCATE bypasses row triggers; blocked by statement
trigger + REVOKE TRUNCATE.

## Lock resource and database-side serialization (proof required)
The journal_entry row is the logical serialization key, but an application-only SELECT FOR UPDATE convention is NOT a database guarantee. Every trigger/function path that mutates journal_line, changes journal_entry status, creates a reversal, or closes a fiscal period must acquire the required parent/period locks itself using one documented global lock order. For a line moved between entries, lock both parent rows in deterministic key order before validating either. Posting and period close must use a compatible period-row lock protocol. The exact SQL must be implemented against the actual schema and tested with overlapping transactions; do not mark this design accepted until those tests pass.

## Single-row CHECK constraints (cannot span rows)
journal_line: debit >= 0, credit >= 0, NOT (debit > 0 AND credit > 0).
journal_entry: status <> 'posted' OR (posted_at IS NOT NULL AND posted_by IS NOT NULL).
Partial unique index: (source_module, source_doc_id, posting_kind)
  WHERE status IN ('posted','reversed') AND source_doc_id IS NOT NULL.
  Allows draft duplicates; prevents duplicate posted source effects.

## Trigger set (all ENABLE ALWAYS)
T1 journal_line AFTER INSERT OR UPDATE OR DELETE CONSTRAINT TRIGGER
   DEFERRABLE INITIALLY DEFERRED ROW. Enqueue OLD.entry_id and NEW.entry_id
   (both if entry_id changed). Deferred constraint triggers are row-level and are queued per affected row. Deferral changes execution time, not event cardinality. If a transaction-local pending-ID table is used to deduplicate work, its enqueue/drain lifecycle, transaction isolation behaviour, rollback semantics, and trigger ordering must be implemented and tested. Otherwise explicitly accept per-row revalidation and benchmark it; do not claim one validation per distinct entry without proof.
T2 journal_entry AFTER INSERT OR UPDATE OF status CONSTRAINT TRIGGER
   DEFERRABLE INITIALLY DEFERRED ROW. Enqueue NEW.id (and OLD.id if changed).
   At COMMIT run STRUCTURAL validation; additionally run TRANSITION validation
   when the entry is newly posted in this transaction (covers INSERT-as-posted
   and draft->posted with no line mutation).
T3 journal_line BEFORE INSERT OR UPDATE OR DELETE immediate. For INSERT, inspect NEW.entry_id; for UPDATE/DELETE inspect OLD and NEW parent entries. Reject any operation that would add, alter, move, or remove a line belonging to a posted/reversed entry. The database-side serialization protocol must be implemented and proven independently of application conventions. Reject if OLD parent or NEW
   parent status IN ('posted','reversed'). Blocks moves into/out of finalized
   entries and any mutation of finalized lines.
T4 journal_entry BEFORE UPDATE immediate. If OLD.status='posted', allow only
   posted->reversed with a whitelist (status, reversed_at, reversed_by,
   reversal_entry_id); reject any other column change. If OLD.status='reversed',
   reject all updates.
T5 journal_entry BEFORE DELETE immediate. Reject if OLD.status IN ('posted','reversed').
T6 BEFORE TRUNCATE statement trigger on journal_entry and journal_line: raise.
   Plus REVOKE TRUNCATE from runtime roles.

## Validation functions
STRUCTURAL (any touched posted/reversed entry, final txn state):
  - COUNT(lines) >= 1 else journal.empty_posted.
  - SUM(debit) = SUM(credit) exactly (NUMERIC) else journal.unbalanced.
  - every line: exactly one of debit/credit > 0 else journal.line_invalid.
  - line org/branch/currency/account consistent with entry (composite FKs + checks).
  - DOES NOT re-check fiscal period openness (historical posted entries live in
    closed periods; re-checking would break reversals and later commits).
TRANSITION (only when newly posted in this txn):
  - fiscal period open else journal.period_closed.
  - source uniqueness (partial unique index) else journal.duplicate_source.
  - posting metadata complete (posted_at, posted_by, period, org, branch, currency).
  - reversal linkage must be enforced transactionally: referenced reversal exists, is posted and balanced, is a true contra-entry for the original, matches org/branch/currency, is linked exactly once, and cannot be reused to reverse another original. Implement with schema constraints plus a DB-owned transactional validation path; a status whitelist alone is insufficient.

## Pending-set dedup (correctness must not depend on it)
Implementation SHOULD use a transaction-local temp table ON COMMIT DELETE ROWS
to dedup affected entry ids and validate each entry once at COMMIT. Per-event
re-validation is also correct (idempotent) but must be benchmarked. Proof tests
MUST cover multi-line transactions, entry_id moves, and rollback of pending rows.

## Concurrency
- Same-source double post: partial unique index -> 23505.
- Line mutation racing with posting: must be serialized by database-owned trigger/function locking, not by caller discipline; prove both transaction orders.
- Period close racing posting: define and implement a single period-row lock order for both operations; prove both transaction orders and rollback behaviour.

## Direct SQL
All triggers fire regardless of client. CHECKs + partial unique index + triggers
cover INSERT-as-posted, status UPDATE, line INSERT/UPDATE/DELETE, entry DELETE,
TRUNCATE, entry_id moves, and posted-column edits. No application gate is required
for the guarantee.

## Acceptance test matrix (future PG17 integration tests; NOT executed)
| # | Scenario | Expected |
|---|---|---|
| 1 | balanced draft -> posted | commit ok |
| 2 | unbalanced draft -> posted | abort journal.unbalanced |
| 3 | empty draft -> posted | abort journal.empty_posted |
| 4 | INSERT entry directly as posted, balanced | commit ok |
| 5 | INSERT entry directly as posted, empty | abort journal.empty_posted |
| 6 | INSERT entry directly as posted, unbalanced | abort journal.unbalanced |
| 7 | posted: line INSERT direct SQL | reject journal.line_immutable |
| 8 | posted: line UPDATE | reject journal.line_immutable |
| 9 | posted: line DELETE | reject journal.line_immutable |
| 10 | move line between entries (entry_id UPDATE) | reject if either parent finalized |
| 11 | posted entry: edit non-whitelisted column | reject journal.entry_immutable |
| 12 | posted entry: DELETE | reject journal.entry_immutable |
| 13 | TRUNCATE journal_line / journal_entry | reject |
| 14 | multi-mutation txn (del 3, ins 2, post) | final state validated correctly; deduplication only if separately implemented and proven |
| 15 | direct SQL status='posted' unbalanced | abort journal.unbalanced |
| 16 | app vs DB validation agree | same invariant; app better code |
| 17 | rollback after partial inserts | no posted journal persists |
| 18 | two concurrent same-source posts | second 23505 |
| 19 | period close races posting | poster waits; closed -> rejected |
| 20 | historical posted entry in closed period, later txn | structural ok; no period re-check |
| 21 | posted -> reversed + balanced contra-entry | allowed; original lines immutable |
| 22 | reversed entry: any update | reject |
| 23 | zero-amount line in posted journal | abort journal.line_invalid |
| 24 | line with both debit and credit > 0 | abort (CHECK) |
| 25 | negative amount | abort (CHECK) |
| 26 | session_replication_role=replica | ENABLE ALWAYS triggers still fire |

Release gate for finance acceptance (P0.4 G-05). Tests specified, not executed.

## References
[[1]] https://www.postgresql.org/docs/current/pgstatstatements.html
[[7]] https://www.postgresql.org/docs/current/contrib.html
[[11]] https://www.postgresql.org/docs/current/sql-createtrigger.html
[[23]] https://boringsql.com/posts/pg-stat-statements-part-2/
