# D7. Concurrency Testing Catalogue (genuine races, real PostgreSQL)

Execution rules [R]: each scenario uses TWO OR MORE independent DB connections/sessions in separate
threads or processes, coordinated by a barrier so operations genuinely overlap. A test that runs
operations sequentially and merely asserts the final number is NOT a concurrency test and is
rejected in review. Isolation = READ COMMITTED (P0.1 ADR-009). Timeouts mandatory (pytest-timeout)
so deadlocks fail rather than hang. Each scenario runs on its own database; cleanup truncates only
its own fixtures. Repeat each scenario N times (default 20 [A]) to surface intermittent ordering.

| ID | Initial state | Competing operations | Expected result | Mechanism | Failure response |
|---|---|---|---|---|---|
| A | one balance: on_hand 1000 kg, reserved 0 | two users reserve 700 kg each, same key | exactly one succeeds; total reserved <= 1000; other rejected | same balance row FOR UPDATE; post-lock re-check | loser: inventory.insufficient_available (409) |
| B | one lot balance 500 kg, no reservations | two issues of 500 kg | exactly one issue committed; on_hand 0; two movement rows never both succeed | balance row lock + availability re-check + CHECK >= 0 | loser: insufficient_available |
| C | shared paddy balance 1000 kg | two production batches consume 600 kg each | total consumed <= 1000; balances == SUM(movements); WIP consistent | canonical sorted multi-key locks; deadlock retry | loser retried (bounded) or rejected; no lost update |
| D | one approved journal, unposted | two post requests, same source doc | exactly ONE posted entry; one journal set of lines | unique (source_module, source_doc_id, posting_kind) + idempotency + state guard | second returns first result (no duplicate) |
| E | balance 0 kg | receipt +1000 kg and issue 500 kg concurrently | final on_hand correct (500 or issue rejected if it ran first); never negative; ledger reconciles | same balance row lock serializes; availability re-check | issue may fail cleanly; no corruption |
| F | open fiscal period; one draft journal | posting races with period close | no posting lands in closed period | poster FOR SHARE on period; closer FOR UPDATE; status re-check after lock | poster rejected finance.period_closed, or close waits |
| G | receipt submitted; response lost | client retries with SAME idempotency key; and a retry with DIFFERENT payload | same key -> identical stored result, one business effect; different payload -> 409 | idempotency_record unique (org, actor, command, key) + request hash | idempotency.conflict (409) on payload mismatch |

Additional inherited scenarios (P0.1 D10) mapped here: duplicate accounting event processing (inbox
unique event id), interrupted inter-branch transfer (in-transit location; no half pairs), production
failure after inputs consumed (value remains in WIP; recoverable).

## Assertions required in every scenario
1. Final balances == SUM(movement ledger) for every affected key (zero drift).
2. SUM(debit) == SUM(credit) for every journal created.
3. No negative on_hand; reserved <= on_hand.
4. Exactly-once business effect for duplicates.
5. Loser receives a documented domain error code, never a 500 or silent partial write.
6. No orphan rows in any module schema after rollback.

## Gate
This suite is the acceptance gate for ADR-009 / ADR-DB-009 (Proposed). Until it passes reproducibly
on the pinned PG major, inventory and finance implementations are NOT accepted. [T]
