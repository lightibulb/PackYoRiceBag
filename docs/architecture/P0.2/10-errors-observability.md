# D10. Error Handling and Observability

## Error taxonomy (platform/errors.py base; module subclasses)
| Class | HTTP | Code example | Logged | Stack to client |
|---|---|---|---|---|
| RequestValidationError | 422 | validation.invalid_field | INFO | no |
| RequestBodyTooLargeError | 413 | platform.request_body_too_large | access log INFO | no |
| DomainRuleViolation | 409 | inventory.insufficient_available | INFO/WARNING | no |
| AuthorizationError | 403 (401 unauth) | iam.forbidden | WARNING | no |
| NotFoundError | 404 | procurement.receipt_not_found | INFO | no |
| ConflictError | 409 | workflow.invalid_transition | INFO | no |
| IdempotencyConflict | 409 | idempotency.conflict | WARNING | no |
| ConcurrencyError | 409 | platform.concurrency_retry_exhausted | WARNING | no |
| InfrastructureError | 503 | platform.database_unavailable | ERROR | no |
| UnexpectedError | 500 | platform.internal | ERROR+tracker | no |

Stable machine codes namespaced by module; human message separate; details may carry field errors
but never internals; domain errors are expected flow (no stack spam); infra errors get full stack
in logs/tracker only. Request-body-limit rejections run inside the correlation middleware and use
the same RFC 9457 shape, correlation id (`instance`), and `X-Request-ID` header.

## API error format (RFC 9457 problem+json)
Fields: type, title, status, detail (safe human text), code (machine), instance (correlation id),
errors[] (field-level for 422). Frontend maps by code, never parses detail. Stack traces, DB
credentials, SQL, internal paths NEVER serialized to clients (architecture test asserts shape).

## Logging
Structured JSON, one event/line; correlation id middleware; worker jobs carry job_id + outbox event
id. Context on every log: correlation_id, user_id, org_id, branch_id, module, operation; commands add
idempotency_key and document number. Transaction identity = idempotency key/doc ref, not PG txid.
Levels: DEBUG dev-only; INFO transitions; WARNING expected conflicts/authz; ERROR infra/unexpected.
No print() in runtime (lint rule).

## Never logged
Passwords, Argon2 hashes, session tokens/cookies, CSRF tokens, DB URLs/credentials, full bank account
numbers, full party financial statements, raw SQL with parameter values. Mask by default; allowlist
fields. Audit-sensitive READS go to AuditLog, not operational logs.

## Audit vs operational logs vs ledgers (three distinct artifacts)
| | AuditLog | Operational logs | Ledgers/journals |
|---|---|---|---|
| Purpose | immutable business record | diagnostics | financial/stock truth |
| Written | in business txn | outside txn, best-effort | in business txn |
| Content | who/when/what/before/after + refs | timing, errors, context | movements/journal lines |
| Retention | >=7y [A, O R-18] | short (30d [A]) | permanent |
| Mutable | never | rotatable | never (reversal only) |

## Metrics
/healthz + /readyz; pg_stat_statements; slow-query 500ms [A]; request duration per route (log-derived,
no Prometheus stack); error tracker with PII scrubbing; external uptime; alert <5min [A].
