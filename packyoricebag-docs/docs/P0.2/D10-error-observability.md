# D10 — Error Handling and Observability

## Error taxonomy

All errors originate as `DomainError` subclasses in
`packages/primitives/errors` (base) and per-module `domain/errors/`
(specific subclasses).

~~~text
DomainError  (base; has code: string, message: string, details?: object)
├── ValidationError           → 400
├── RuleViolationError        → 422
├── NotFoundError             → 404
├── ConflictError             → 409
├── ConcurrencyError          → 409 or 503 (depending on cause)
├── AuthenticationError       → 401
├── AuthorizationError        → 403
├── IdempotencyReuseError     → 422
└── IntegrationError          → 502 or 503 (external system failed)

Non-domain:
├── UnexpectedError           → 500 (never exposes internals)
└── InfraError                → 503 (DB down, pool exhausted, etc)
~~~

`code` is a stable SCREAMING_SNAKE string per error type. It is part of
the API contract. Changing a `code` is a breaking change.

The error code namespace is colon-separated by module prefix:

- `INVENTORY:INSUFFICIENT_AVAILABLE_STOCK`
- `FINANCE:PERIOD_CLOSED`
- `PROCUREMENT:DUPLICATE_RECEIPT`
- `IAM:INVALID_CREDENTIALS`
- `SHARED:CONCURRENCY_FAILURE`

Codes are declared in a central `apps/api/src/shared/errors/codes.ts`
constants file, exported once, and imported by the module that raises
them and the contracts schema that describes them. Frontend maps code to
localised messages if needed; it never matches on message text.

## API error envelope

Already defined in P0.1 D11. Repeated here for reference:

~~~json
{
  "error": {
    "code": "INVENTORY:INSUFFICIENT_AVAILABLE_STOCK",
    "message": "Requested 60 kg but only 40 kg available on lot 12345",
    "details": { "lotId": 12345, "available": 40, "requested": 60 },
    "traceId": "8f5c-..."
  }
}
~~~

Rules:

- `message` is user-safe, short, and contains no stack traces, no SQL,
  no file paths, no secret material.
- `details` is optional and restricted to fields the frontend needs
  (identifier, expected versus actual, constraint name).
- `traceId` is always present. It matches the log entry for this request.
- HTTP status is chosen by the error-mapping plugin based on the error
  class. Route handlers never set error status directly.

## Logging

Use `pino` (Fastify default). All log entries are JSON.

### Required fields on every log entry

| Field | Source | When present |
|---|---|---|
| `level` | pino | always |
| `time` | pino | always |
| `msg` | caller | always |
| `traceId` | request context | every request-scoped log |
| `spanId` | request context | every request-scoped log |
| `userId` | session | authenticated requests |
| `orgId` | session | authenticated requests |
| `branchId` | session or header | when in scope |
| `module` | caller | every application-layer log |
| `action` | caller | application-layer logs (e.g., `submit_purchase_receipt`) |
| `durationMs` | timing helper | after completion |

### Log levels

- `fatal` — process cannot continue (DB gone, corruption detected).
- `error` — request failed unexpectedly, worker job failed permanently.
- `warn` — request failed with a domain error (400/422/409) is **not**
  warn by default; warn is for unexpected-but-recoverable (retry
  scheduled, concurrency conflict recovered).
- `info` — significant lifecycle events (user login, document posted,
  period closed, job dispatched).
- `debug` — verbose path tracing; off in prod by default.
- `trace` — off in prod; ad hoc.

### What must never be logged

- Passwords (plaintext or hash).
- Session tokens, CSRF tokens, API keys, any `Authorization` header
  value.
- Full request or response bodies for `/auth/login`,
  `/auth/refresh`, `/auth/change-password`.
- Full PAN or CNIC numbers.
- Full bank account numbers (mask middle digits).
- Full monetary amounts at `info` level or above (log at `debug`).
- File contents.
- SQL parameter values at `info` level or above.

Redaction is configured centrally in the logger bootstrap. A
`redact: [...]` list in `apps/api/src/infra/telemetry/logger.ts` is
authoritative and is checked in code review.

## Audit log — separate from operational log

The audit log is not a log. It is an immutable business table
(`audit_log`) that records **actions**, not states:

- `id` — ULID
- `created_at`
- `actor_user_id`
- `actor_ip`
- `action` — a stable string like `purchase_receipt.submitted`
- `entity_type`, `entity_id`
- `before_json` (nullable; only for updates)
- `after_json` (nullable; only for updates)
- `trace_id` (correlates with the operational log)

Rules:

- Written by an `AuditService` port called from every mutating
  application command.
- Insert-only. Enforced by a trigger.
- Never purged automatically. Retention policy is a runbook decision.
- **Audit records are not the financial ledger.** The financial ledger
  is `journal_entry` and `journal_line`. The stock ledger is
  `stock_movement`. Those are business records, not audit records. They
  live in their modules; the audit log records the *fact* that an action
  happened, alongside the domain records that capture the *business
  state change*.
- **Sensitive actions always audit:** posting a journal, reversing a
  journal, closing a period, approving an adjustment, changing a
  permission, executing a payment. Even if no field differs.

## Observability metrics

Exposed at `/metrics` (Prometheus text format) by the API and worker:

- `http_requests_total{method,route,status_class}` — counter.
- `http_request_duration_seconds{method,route,status_class}` — histogram.
- `db_pool_in_use`, `db_pool_waiting` — gauges.
- `outbox_pending_events` — gauge.
- `jobs_queued`, `jobs_failed_total` — from pg-boss.
- `inventory_drift_total{lot_id}` — counter (incremented by reconcile job).
- `journal_posted_total`, `journal_reversed_total` — counters.
- `production_batches_in_progress` — gauge.

At v1 these are consumed only by a single Prometheus instance (optional)
or queried via `/metrics` during incident review. Introducing a full
observability stack (Loki, Tempo, Grafana) requires an ADR.

## Health endpoints

- `GET /healthz` — liveness, returns 200 always if the process is alive.
- `GET /readyz` — readiness, returns 200 only if DB reachable and
  migrations applied; 503 otherwise.
