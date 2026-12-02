# D9. Transaction and Concurrency Specification

## Default isolation
READ COMMITTED default + explicit row locks (P0.1 ADR-009 Proposed). REPEATABLE READ / SERIALIZABLE
only for designated reconciliation reports if needed, with mandatory 40001 retry. Cite: PG 17
Transaction Isolation (13.2); Explicit Locking (13.3). [V] Row locks, SKIP LOCKED, advisory locks,
ON CONFLICT, deferrable constraint triggers are documented features. [T] Hot-row throughput, lock-
ordering sufficiency, trigger overhead require reproducible tests.

## Transaction boundaries (one command handler = one transaction)
| Operation | Atomic scope | Locks / guards |
|---|---|---|
| purchase receipt | receipt + deductions + lot/movement/balance + valuation + AP journal + outbox | idempotency; state guard; balance locks |
| inventory receipt | lot + movement + balance | balance row FOR UPDATE; unique source |
| stock reservation | reservation + reserved_qty | balance row FOR UPDATE; re-check available |
| stock issue | movement + balance + reservation consume | balance + reservation locks; availability check |
| warehouse transfer | paired movements + balances | canonical sorted balance locks; conservation trigger |
| production input consumption | issue to WIP | balance locks |
| production completion | WIP consume + outputs + genealogy + costing + journal | WIP/output balance locks; mass balance validation |
| sales delivery | reservation consume + issue + COGS + journal | balance locks; idempotency |
| journal posting | entry + lines + subledger + doc state + outbox | period FOR SHARE; unique source; balance trigger |
| fiscal close | reconciliations + period status | period FOR UPDATE; re-check no in-flight posters |

Cross-module: single Session through facades; each callee writes only its schema; caller owns commit.
Any raise rolls back all. Async handlers never correctness prerequisites.

## Locking primitives
- SELECT FOR UPDATE on balance rows (single-table key lookup; create-if-missing via ON CONFLICT then lock).
- SELECT FOR NO KEY UPDATE when not modifying key columns (weaker; does not block FOR KEY SHARE) [V].
- Re-check business predicate AFTER lock acquisition (READ COMMITTED locking-read re-evaluation) [V].
- Canonical sorted multi-key lock order (deadlock avoidance) [T].
- Optimistic version columns on mutable drafts (If-Match).
- Atomic conditional state transitions (UPDATE ... WHERE status=... RETURNING).
- Advisory transaction locks for NumberSeries and singleton jobs [V].
- No joined FOR UPDATE reads (locks all joined tables' rows — pitfall).

## Race condition matrix
| Scenario | Consistency | Mechanism | Retry / failure |
|---|---|---|---|
| two reserve same stock | never over-reserve | same balance row lock; re-check reserved | loser gets insufficient_available or partial per policy |
| two issue same lot | never over-issue | same balance lock; availability re-check | loser fails cleanly |
| two batches consume shared stock | no lost update/deadlock livelock | canonical sorted locks; bounded deadlock retry | loser retries whole idempotent command or fails |
| two post same journal | exactly-once | unique source ref + idempotency + state guard | second returns first result |
| receipt and issue concurrent | correct available | same balance lock serializes | order determined by lock acquisition |
| period closes while posting | no posting into closed | poster FOR SHARE; closer FOR UPDATE; re-check | one waits; closed -> rejected |
| duplicate request after timeout | exactly-once effect | idempotency record (key+hash+response) | same key+hash -> stored result; different hash -> 409 |

Retry: 40P01 deadlock / 40001 serialization, max 3 jittered backoff, ONLY with idempotency key.
Domain errors never retried. Commit-ambiguity: re-execute with same key; stored result resolves.

## Idempotency and uniqueness
platform.idempotency_record: unique (org_id, actor_id, command, key); request_hash; response_snapshot;
status. Retention 90 days [A] then archive. Same key + same hash -> stored result; different hash -> 409.
Duplicate events: platform.inbox unique event_id inserted in same txn as effects. Outbox at-least-once
+ inbox dedup = effectively-once inside DB. Unique source refs prevent duplicate receipts/movements/
payments/journals.
