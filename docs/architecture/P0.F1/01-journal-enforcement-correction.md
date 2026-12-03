# P0.F.1 Task B - Journal-Balance Enforcement Correction (T-02 Critical)

Refines P0.3 D8 / ADR-DB-008. ADR-008 Accepted status preserved.

## Defect in prior spec
A DEFERRABLE constraint trigger only on journal_line (INSERT/UPDATE) misses:
- draft -> posted status change on journal_entry with no line mutation;
- empty journals (zero lines);
- direct SQL UPDATE journal_entry SET status='posted';
- DELETE of lines (not covered by INSERT/UPDATE-only trigger).

## Corrected four-trigger design (specification; NOT implemented here)
Trigger 1 - journal_line balance (AFTER INSERT OR UPDATE OR DELETE,
  DEFERRABLE INITIALLY DEFERRED, row-level). At COMMIT, resolve parent via
  NEW.entry_id / OLD.entry_id. If parent is posted (or becoming posted in this
  txn): require COUNT(lines)>=1 else journal.empty_posted; SUM(debit)=SUM(credit)
  else journal.unbalanced; each line debit>=0, credit>=0, exactly one non-zero
  else journal.line_invalid. Draft parents: no enforcement.

Trigger 2 - journal_entry status transition (AFTER UPDATE OF status,
  DEFERRABLE INITIALLY DEFERRED, row-level). At COMMIT, if NEW.status='posted'
  and OLD.status<>'posted': same line-count/balance/validity checks; fiscal
  period open else journal.period_closed; source uniqueness else
  journal.duplicate_source. If OLD.status='posted' and NEW.status not in
  (posted,reversed): journal.entry_immutable.

Trigger 3 - journal_line immutability (BEFORE UPDATE OR DELETE, immediate).
  If parent posted: journal.line_immutable. Blocks any origin (app/psql/ORM).

Trigger 4 - journal_entry posted immutability (BEFORE UPDATE, immediate).
  If OLD.status='posted' and NEW.status not in (posted,reversed):
  journal.entry_immutable.

## Semantics notes
- DEFERRABLE INITIALLY DEFERRED fires at COMMIT, seeing final txn state, so
  multi-line mutations in one txn are evaluated once on the final state (no
  false intermediate failures).
- BEFORE immutability triggers fire immediately, independent of deferral.
- Triggers fire on ANY write path; direct SQL cannot bypass.
- Concurrency: unique(source_module,source_doc_id,posting_kind) rejects second
  post (23505); app locks fiscal_period (FOR SHARE poster / FOR UPDATE closer);
  Trigger 2 re-checks period at COMMIT as backstop.
- App validation gives early friendly errors; DB triggers are the guarantee.
  Both enforce identical invariants; neither replaces the other.

## Verification matrix (future PG17 integration tests; DO NOT exist yet)
| # | Scenario | Expected |
|---|---|---|
| 1 | balanced draft -> posted | commit ok |
| 2 | unbalanced draft -> posted | abort journal.unbalanced |
| 3 | empty draft -> posted | abort journal.empty_posted |
| 4 | posted: INSERT line direct SQL | reject journal.line_immutable |
| 5 | posted: UPDATE line | reject journal.line_immutable |
| 6 | posted: DELETE line | reject journal.line_immutable |
| 7 | multi-mutation txn (del 3, ins 2, post) | evaluated at COMMIT on final state |
| 8 | direct SQL status='posted' unbalanced | abort journal.unbalanced (Trigger 2) |
| 9 | app vs DB validation agree | same invariant, app better code |
| 10 | rollback after partial inserts | no posted journal persists |
| 11 | two concurrent same-source posts | second 23505 |
| 12 | period close races posting | poster waits; closed -> rejected |

Release gate for finance acceptance (P0.4 G-05). Tests specified, not executed.
