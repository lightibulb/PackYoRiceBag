# D6. Database and Transaction Testing

## Mandatory real-PostgreSQL list [V requirement]
Transactions and rollback; isolation levels; row locking (FOR UPDATE / FOR NO KEY UPDATE / FOR SHARE);
unique and foreign keys; composite org FKs; DEFERRABLE constraint triggers (journal balance, transfer
conservation); immutability triggers; JSONB policy payloads; migrations; concurrent operations;
advisory locks and NumberSeries; outbox SKIP LOCKED claims. RLS is deferred (P0.3 DB-010) — no RLS
tests until adopted. SQLite/mocked sessions are forbidden for all of the above.

CI provisions a PG service container at the PostgreSQL 17; local Termux uses a native cluster.
Each worker gets its own database built by running the full Alembic chain (not metadata.create_all),
so tests exercise the real migrated schema including triggers and grants.

## Transaction verification matrix (per operation)
Operations: purchase receipt, stock reservation, stock issue, warehouse transfer, production input
consumption, production completion, sales delivery, journal posting, period closing.

For EACH operation assert:
| Case | Expected |
|---|---|
| successful commit | all intended rows present; balances/journals consistent; outbox emitted |
| validation failure | nothing written; documented error code |
| mid-operation exception (injected late) | full rollback; zero partial inventory/accounting rows |
| explicit rollback | same as above; no orphan lots/lines |
| duplicate request (same idempotency key) | exactly one business effect; stored result returned |
| concurrent request | see D7; no lost update, no double effect |
| recovery after failure | retry with same key completes or returns prior result; state consistent |

## Specific DB assertions
- Journal balance: attempt to commit an unbalanced posted entry directly at DB level -> deferred
  trigger rejects at COMMIT (proves enforcement independent of application code). ADR-008 gate.
- Posted immutability: UPDATE/DELETE on posted journal lines, stock movements, audit -> rejected.
- Transfer conservation: unpaired transfer lines -> rejected at COMMIT.
- Negative stock: direct UPDATE producing negative on_hand -> rejected by CHECK.
- Reservation bound: reserved_qty > on_hand -> rejected.
- Composite org FK: child referencing another org parent -> rejected.
- Duplicate posting: second insert with same (source_module, source_doc_id, posting_kind) -> rejected.
- NumberSeries: concurrent allocation yields distinct, gapless-on-commit numbers.

## Migration testing
Fresh DB builds from full chain; upgrade from each supported prior revision; data-migration
correctness on a seeded clone; FK/index/constraint presence verified post-upgrade; interrupted
migration leaves no unknown partial state (transactional DDL rollback) EXCEPT non-transactional
operations (CONCURRENTLY index) which must have a documented, tested cleanup path.
Downgrade tested only where the migration declares itself reversible; destructive migrations are
declared irreversible and verified via restore, not downgrade (P0.3 D12).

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
