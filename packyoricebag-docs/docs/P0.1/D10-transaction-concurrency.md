# D10 — Transaction and Concurrency Specification

## Defaults

- **Isolation level:** `READ COMMITTED` for the majority of operations.
- **Financial postings (creating a `journal_entry`):** SERIALIZABLE where feasible, or `READ COMMITTED` plus explicit locking plus deferred balanced-check. **Decision:** `READ COMMITTED` with the deferred balanced trigger and unique posting-index; SERIALIZABLE is used only for period close and multi-entry reports that must be consistent snapshots.
- **Stock movement and reservation:** `READ COMMITTED` plus `SELECT ... FOR UPDATE` on the specific `stock_balance` row(s).
- **Idempotency:** every mutating API accepts `Idempotency-Key` header. Repeated requests return the original response.

## Locking strategy

| Operation | Lock |
|---|---|
| Stock balance update | `SELECT ... FOR UPDATE` on `stock_balance` row(s) |
| Reservation increment | Single statement `UPDATE ... WHERE qty_on_hand - qty_reserved >= :qty` (atomic; no separate lock) |
| Reservation decrement (fulfil, expire) | `SELECT ... FOR UPDATE` on the reservation row |
| Posting to a journal entry | none — entry is created atomically; unique reference prevents dupes |
| Period close | Advisory lock `pg_advisory_xact_lock(hash(period_close, period_id))` plus SERIALIZABLE |
| Voucher number sequence | `SELECT ... FOR UPDATE` on `voucher_series` row (one per series per org); alternative: `nextval` on a Postgres sequence is faster but does not guarantee gap-free numbering. **Decision:** voucher numbers may have gaps (accounting preference is per-series sequences), documented as ASSUMPTION-FIELD-VALIDATION. |
| Production batch consume plus emit | Balance row locks on every input lot plus inserts on all output lots, one transaction |

## Scenario playbook

### S1 — Two users reserve the same stock simultaneously

User A and B both call reserve on a lot with 100 kg available; both request 60 kg.

Resolution: `UPDATE stock_balance SET qty_reserved = qty_reserved + 60 WHERE lot_id = $1 AND qty_on_hand - qty_reserved >= 60 RETURNING id`.

Postgres serialises these `UPDATE`s on the same row. First one succeeds (returns a row); second one matches zero rows and returns `insufficient_available` (HTTP 409). No lock ordering issue because there is exactly one row per lot.

### S2 — Two users issue the same inventory lot simultaneously

User A and B both dispatch 40 kg from a lot with 50 kg on hand. Both go through the same `UPDATE ... WHERE qty_on_hand >= :qty`.

Resolution: identical to S1 — the second fails or succeeds atomically based on ordering. Additionally the reservation they are fulfilling is `FOR UPDATE`-locked, ensuring the reservation state cannot be double-fulfilled.

### S3 — Two production batches consume stock simultaneously

Two batches consume the same input lot. Each stage-input handler locks the `stock_balance` row of its input lot for update, then writes a `stock_movement` and updates the balance.

Resolution: row locks serialise. If input exists for both, both succeed in some order. If not, the later batch fails at `qty_on_hand >= :qty` and rolls back **all its stages** (batch is one transaction). No partial batch is ever committed.

### S4 — User submits the same purchase receipt twice

Endpoint `POST /purchase-receipts/:id/submit` is idempotent.

- Idempotency key header cached in `idempotency_key` table with request fingerprint and stored response.
- Additionally, state transition is guarded: `UPDATE purchase_receipt SET state=submitted WHERE id=$1 AND state=draft RETURNING id`. If no row, return 409 conflict (already submitted or invalid state).

Resolution: only one transition succeeds. Journal and stock are created exactly once thanks to the state guard, the unique posting index, and idempotency key.

### S5 — Accounting event processed twice

Outbox consumers use `pg-boss` jobs keyed by `outbox_id`; pg-boss deduplicates. Handlers are also idempotent: for a `journal.posted` handler that sends an email, the notification record has a unique `(outbox_id, channel)` index. Duplicate delivery is a no-op.

### S6 — Journal posted while a fiscal period is being closed

`POST /periods/:id/close` acquires `pg_advisory_xact_lock(hashtext(period_close), period_id)` before checking. `PostingPort.post` does not check the lock but a `BEFORE INSERT` trigger on `journal_entry` refuses rows whose period has `state=closed` or `state=closing`. This means one of the following happens:

- Posting wins, appears before close, and is included in the trial balance.
- Close wins, posting fails with `period_closed`.

There is no partial state where a posted entry exists in a closed period.

### S7 — Warehouse transfer interrupted mid-flight

A transfer is one transaction: `TRANSFER_OUT` on source plus `TRANSFER_IN` to `IN_TRANSIT`. If the transaction commits but the physical receipt does not occur, the goods stay visible in `IN_TRANSIT`. A separate transaction `TRANSFER_RECEIVE` moves them to the destination. If the initial transaction fails, nothing is written. **No intermediate state is persisted through partial writes.** Goods are never lost — they are in one of three explicit locations.

### S8 — Production batch fails after consuming inputs but before recording outputs

The batch creation is a single transaction: input movements plus output lot creations plus balance updates. If it fails, **everything rolls back** — no inputs were consumed. This is achieved by **not** splitting the transaction across async operations.

If an *external* failure occurs (for example the API process crashes between commit and response), the batch is either committed (both sides) or not (neither). There is no window where inputs are consumed without outputs.

## Idempotency

- Every mutating endpoint requires `Idempotency-Key` header.
- Table `idempotency_key(id, key, endpoint, request_hash, response_json, expires_at)`. Unique on `(key, endpoint)`.
- On request: compute `request_hash = sha256(body + auth-context)`. If a row exists with the same hash, return the stored response (with `Idempotent-Replay: true` header). If a row exists with a different hash, return 422 (key reused with different payload).
- TTL: 24 hours; cleanup by worker.

## Retries and deadlock

- Application-level retry with **exponential backoff** for `serialization_failure` and `deadlock_detected` (Postgres error codes `40001`, `40P01`) — max 3 attempts, jitter added.
- Do **not** retry `foreign_key_violation`, `unique_violation`, or business errors. Only retry transaction aborts.
- Deadlock avoidance by **lock ordering**: when locking multiple balance rows, always order by `lot_id ASC` in a documented fashion.

## Outbox pattern

- Table `outbox(id, aggregate_type, aggregate_id, event_type, payload, created_at, dispatched_at NULL, attempts, last_error NULL)`.
- Written in the same transaction as the source change.
- A worker drains `outbox WHERE dispatched_at IS NULL ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED` and dispatches locally (in-process handlers) and to pg-boss.
- Payload is JSON; versioned by `event_type@version`.
- Old rows are pruned after 30 days.

## Verified vs unverified assumptions

| Item | Status |
|---|---|
| `UPDATE ... WHERE available >= :qty RETURNING` is atomic in Postgres | **VERIFIED** (MVCC row update semantics) |
| `FOR UPDATE` serialises balance updates | **VERIFIED** |
| Deferred constraint trigger fires at commit | **VERIFIED** (`CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED`) |
| SERIALIZABLE prevents phantom reads for close | **VERIFIED** (SSI in Postgres) |
| Lock ordering ensures no deadlocks in multi-balance batch transactions | **ASSUMPTION** — must be exercised under load test (k6) before go-live |
| Postgres `pg_advisory_xact_lock(hashint4, hashint4)` variant stability across versions | **VERIFIED** — 2-int signature available since 9.4 |
