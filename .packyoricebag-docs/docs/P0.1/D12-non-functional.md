# D12 — Non-Functional Requirements

All numeric targets are **provisional assumptions** to be validated in the first months of production use.

## Data integrity (primary)

- **DI-1** Zero unbalanced posted journals. Enforced by deferred trigger plus integration tests.
- **DI-2** Zero negative physical stock in production. Enforced by DB constraint plus movement trigger.
- **DI-3** Every stock balance reconciles to its movement sum on demand within 5 s per lot.
- **DI-4** Every posted journal entry references a source document or is of an explicitly manual voucher type.
- **DI-5** Any tampering attempt (UPDATE on posted journal or movement) raises an exception; a nightly job queries `pg_stat_user_tables` to detect direct writes if any.

## Availability

- **AV-1** Target uptime **99.5%** for the API during business hours (13 hours, 6 days per week, that is 78 h/week). Measured monthly.
- **AV-2** Planned maintenance windows: max 60 min, announced 24 h ahead.
- **AV-3** System must survive a Postgres restart without manual intervention (Docker `restart: unless-stopped`).
- **AV-4** RPO at most 24 h (nightly backup); RTO at most 4 h.

## Performance (single mill reference load)

Reference load: 30 concurrent users, 50 weighbridge tickets/day, 5 production batches/day, 200 invoice lines/day.

- **PE-1** `GET /api/v1/stock-balances?warehouse=...` P95 at most 400 ms (cold), at most 120 ms (warm) at 100 k lots.
- **PE-2** Weighbridge ticket submit (create plus QC plus receipt plus journal) P95 at most 800 ms.
- **PE-3** Production batch completion (consume plus emit plus journal) P95 at most 1.5 s for 8 outputs.
- **PE-4** Trial balance (single period) P95 at most 2 s at 500 k journal lines.
- **PE-5** Stock valuation report P95 at most 5 s at 500 k movements (materialised view refresh may be async up to 60 s staleness).

## Scalability

- **SC-1** Schema and code support 100 branches and 50 M stock movements **without redesign** (not necessarily at acceptable performance without further tuning).
- **SC-2** Horizontal scaling of API requires no code change — it should work with multiple API containers behind Caddy once sessions are shared via Postgres (which they already are).
- **SC-3** Reports must be refreshable offline via materialised views, so reporting load does not contend with operational writes.

## Security

- **SE-1** No secret in source control (git hook plus CI scan).
- **SE-2** Passwords meet minimum complexity; rate-limited login; account lockout after 10 failures within 15 min.
- **SE-3** All API traffic over TLS 1.2 or later; HSTS header set.
- **SE-4** All user-provided text rendered as escaped text on the SPA (React default); no `dangerouslySetInnerHTML` on user data.
- **SE-5** Security headers: CSP (strict), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` minimal.
- **SE-6** Cross-org data leakage: verified by an integration test suite per module (`org_isolation_test`).

## Maintainability

- **MA-1** Every module has a README with its public interface, invariants, and tests.
- **MA-2** Domain invariants are enforced **inside the domain layer plus DB constraints**; not only in controllers.
- **MA-3** No global mutable singletons; dependency injection at the composition root.
- **MA-4** Public interfaces are typed and stable; internal refactors do not break tests across module boundaries.

## Observability

- **OB-1** Structured JSON logs with `trace_id`, `user_id`, `org_id`, `path`, `latency_ms`.
- **OB-2** Every request emits a log line; errors emit full stack; PII (passwords, tokens, full addresses) redacted.
- **OB-3** Metrics: `/metrics` Prometheus endpoint (request count, latency histogram, DB pool, job queue depth). v1 scraped by a single-node Prometheus or queried from logs; no full Prometheus deployment required at go-live (assumption).
- **OB-4** Health endpoints: `/healthz` (liveness), `/readyz` (readiness — checks DB plus migrations applied).
- **OB-5** Alerts: any 5xx rate above 1 percent for 5 min; backup job failure; outbox lag above 5 min; job failure count above 10/h.

## Recoverability

- **RE-1** Restore from nightly backup to a scratch DB in a documented procedure of at most 30 min (must be rehearsed before go-live).
- **RE-2** Point-in-time recovery via WAL archiving — **not in v1**, planned for v1.1. RPO until then is 24 h.
- **RE-3** Documented restore runbook in repo.

## Accessibility

- **AC-1** WCAG 2.1 AA for primary user flows (data entry, reporting).
- **AC-2** Keyboard-only navigation works for weighbridge and stock entry flows (operators may not use a mouse).

## Usability

- **US-1** Weighbridge ticket entry time target: at most 45 s for a returning operator (assumption).
- **US-2** Critical forms support barcode and keyboard-wedge input.

## Testability

- **TE-1** At least 85 percent line coverage on `domain/` and `application/` folders per module.
- **TE-2** Every aggregate root has an integration test that exercises its invariants against a real Postgres.
- **TE-3** Property-based tests for journal balance, mass balance, and reservation does not exceed availability.
- **TE-4** Every scenario in D10 has a corresponding integration test named `S1_...` through `S8_...`.
