# P0.F.3 Required Engineering Closure

**Status: BLOCKED.** Documentation reconciliation is not database enforcement.

The following work cannot be safely auto-generated without inspecting the actual
schema, migration history, trigger functions, role grants, and test harness.

## Required implementation work

1. **Posted journal line immutability**
   - T3 must cover INSERT, UPDATE, and DELETE.
   - Direct INSERT into a posted/reversed entry must be rejected.
   - A move between entries must validate and serialize both parents.
   - Protect against TRUNCATE and privilege-based bypasses.

2. **Database-owned concurrency**
   - Do not rely on application code remembering to lock parent rows.
   - Implement a database-owned lock protocol for line mutation, posting, reversal,
     period close, and moving lines between entries.
   - Define one deterministic lock order, including parent journal and fiscal period.
   - Prove both race orderings with two independent PostgreSQL connections.

3. **Reversal integrity**
   - Enforce existence and posted/valid status of the contra-entry.
   - Enforce same organization, branch, and currency.
   - Enforce exact one-to-one linkage and prevent re-use.
   - Validate true debit/credit contra amounts and transactional atomicity.

4. **Deferred trigger behaviour**
   - PostgreSQL deferred constraint triggers remain row-level.
   - Implement and prove a pending-ID deduplication mechanism, or accept and benchmark
     repeated validation. Do not describe per-row events as one event per entry.

5. **Real PostgreSQL proof suite**
   - Balanced/unbalanced/empty direct inserts as posted.
   - Direct line INSERT/UPDATE/DELETE against posted and reversed entries.
   - Entry DELETE, TRUNCATE, entry_id moves, posted metadata edits.
   - Reversal misuse cases and cross-org/branch/currency mismatch.
   - Concurrent post-vs-line-write, post-vs-period-close, and duplicate source posts.
   - Rollback, deadlock/retry, and trigger-disable privilege tests.

## Release rule

Do not mark ADR-DB-008 or ADR-DB-009 accepted for implementation release until
the integration tests pass against PostgreSQL 17 and the evidence is committed.
SQLite or sequential unit tests are not substitutes.
