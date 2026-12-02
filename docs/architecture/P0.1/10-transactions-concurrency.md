# D10. Transaction and Concurrency Specification

## Baseline rules [R]
- One command handler = one transaction boundary; it opens the DB transaction, orchestrates module
  services, commits. Module services never commit on their own when called inside a command.
- Isolation: **READ COMMITTED** default + explicit row locks. REPEATABLE READ/SERIALIZABLE only for
  designated reconciliation reports if needed, with mandatory 40001 retry handling.
- Locks: single-table key lookups only for `FOR UPDATE` (no joined locking reads); re-check business
  predicates after acquiring the lock [V: PG locking-read re-evaluation semantics].
- Canonical lock ordering: multi-key commands sort StockBalance keys and lock in ascending order.
- Advisory transaction locks (`pg_advisory_xact_lock`) for number-series allocation and singleton
  jobs [V: documented].
- Deadlock (40P01) / serialization (40001): bounded retry (max 3, jittered backoff) ONLY for commands
  carrying idempotency keys; otherwise surface error.
- Idempotency: IdempotencyRecord (key unique, request hash, response snapshot). Same key + same hash
  ⇒ stored result; same key + different hash ⇒ 409. Required on all stock/financial commands.
- Outbox: row inserted in the SAME transaction as effects; dispatcher claims via
  `FOR UPDATE SKIP LOCKED` [V: PG 9.5+]; at-least-once delivery + consumer inbox dedup ⇒
  effectively-once processing inside the DB.
- Verified vs to-test: row locks, SKIP LOCKED, deferrable constraint triggers, advisory locks,
  ON CONFLICT are documented PG features [V]. Hot-row throughput, lock-ordering sufficiency under
  all code paths, and trigger overhead are [A] requiring the reproducible test suite below.

## Scenario matrix (mandatory test scenarios)
| # | Scenario | Guarantee | Mechanism | Recovery / behaviour |
|---|---|---|---|---|
| 1 | Two users reserve same stock | never over-reserve | both lock same balance row; second re-reads reserved total after lock | second gets insufficient-available domain error or partial-reserve per policy; no partial silent state |
| 2 | Two users issue same lot | never over-issue / silent negative | same balance-row lock; availability re-checked post-lock | loser fails cleanly; retry is user decision |
| 3 | Two batches consume same stock | no lost update, no deadlock livelock | canonical sorted multi-row locking; bounded deadlock retry | loser retries whole command idempotently or fails |
| 4 | Same purchase receipt submitted twice | exactly-once effects | state-transition guard (conditional UPDATE on status, row-count checked) + idempotency key + unique posting source ref | second call returns first result; no duplicate lots/journals |
| 5 | Accounting event processed twice | exactly-once posting | inbox unique event-id insert in same txn as effects; unique (source, kind) on journal | duplicate insert aborts consumer txn; message acked as already-processed |
| 6 | Journal posted while period closing | no posting into closed period | poster takes FOR SHARE on FiscalPeriod row + re-checks status; closer takes FOR UPDATE | one waits; poster re-validates after lock; closed ⇒ rejected |
| 7 | Warehouse transfer interrupted | all-or-nothing (intra); resumable (inter-branch) | intra: single txn rollback. inter: dispatch doc leaves stock in in-transit location; receipt doc completes | in-transit aging report; completion or approved reversal; never half-written pairs |
| 8 | Batch fails after inputs consumed, before outputs | value never vanishes | stage start already moved stock to WIP location (committed doc); completion is separate txn | stock sits valued in WIP; recover by completing, or approved WIP reversal/scrap document; no deletion |

## Retry policy summary
Retryable: 40P01, 40001, transient connection loss BEFORE commit ambiguity is resolved (idempotency
key makes re-execution safe). Never retry: domain invariant failures, validation errors, 23505 on
business uniqueness (translate to domain error). Commit-ambiguity (connection dropped at commit):
re-execute with same idempotency key; stored result resolves outcome.

## Proof-test requirement (gate for ADR-009 acceptance)
A pytest suite spinning real PostgreSQL must demonstrate scenarios 1–8 with concurrent connections
(threads/processes), asserting final ledger/balance/journal state. This suite is a release gate for
any phase touching inventory or finance. SQLite is forbidden for these tests.
