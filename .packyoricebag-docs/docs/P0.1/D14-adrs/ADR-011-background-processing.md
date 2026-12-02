# ADR-011 — Background processing: outbox + procrastinate

**Status:** Proposed
**Date:** P0.1 (revised for Python pivot)

## Context

Need background work: transactional event dispatch, PDF generation,
exports, reconciliation, notifications, cron. Solo dev, Postgres-only
constraint from P0.1 D2.

## Options considered

- Redis-backed queues: `arq`, `saq`, `dramatiq`, `celery`, `rq`. All
  rejected — they violate the Postgres-only constraint.
- `apscheduler` with `SQLAlchemyJobStore` — Postgres-backed but
  scheduler-shaped, not a full queue (retries and dedup require custom
  code).
- **Custom jobs table** — full control, ~300 lines of infrastructure,
  matches pg-boss conceptually.
- **`procrastinate`** — Postgres-backed, mature, retries, cron, async
  worker.

## Decision

Two mechanisms, one Postgres instance:

1. **Transactional outbox** (`outbox` table). Written inside the source
   transaction. Drained by a worker loop using
   `SELECT ... FOR UPDATE SKIP LOCKED`. Idempotent handlers. This is the
   mechanism for **domain events that must fire after commit**.

2. **`procrastinate`** for scheduled jobs (cron) and delayed retries.
   The worker process runs an async procrastinate worker alongside the
   sync outbox drainer.

## Rationale

- The outbox is the natural fit for the P0.1 D10 transactional-outbox
  pattern, independent of language.
- `procrastinate` covers cron and retry without adding infrastructure.
- Rejected: writing our own cron+retry+dedup engine (~500 lines) when
  procrastinate already does it correctly.
- Rejected: Redis-backed queues — adds infrastructure for no gain at
  this scale.

## Consequences

- Positive: no new infrastructure (Postgres only); transactional
  enqueue of events; well-tested worker libraries.
- Negative: two mechanisms to understand — but each has a single clear
  purpose.
- Neutral: worker image = API image with different entrypoint
  (`python -m packyoricebag.worker`).

## Risks

- Procrastinate requires async DB sessions in the worker. API and
  worker use different session factories. **Mitigation:** documented in
  ADR-002; composition roots are separate.
- Outbox drain must be idempotent. **Mitigation:** unique index on
  `(outbox_id, handler_name)` in a `processed_events` table.

## Revisit conditions

- If procrastinate becomes unmaintained, swap to a custom jobs table
  (a mechanical replacement behind the `JobQueue` port).
- If throughput needs exceed Postgres capabilities, introduce Redis with
  a new ADR.
