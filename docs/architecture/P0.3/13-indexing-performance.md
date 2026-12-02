# D13. Indexing and Performance Standards

## Index principles
- PK indexes automatic. FK columns NOT auto-indexed by PG — index them explicitly [V: PG ALTER TABLE / indexes].
- Unique indexes for business uniqueness.
- Composite indexes driven by query patterns (org_id, branch_id, date DESC) for ledgers/docs.
- Partial indexes for hot subsets (active reservations, open periods, unprocessed outbox).
- Expression indexes only for measured hot expressions.
- Covering indexes (INCLUDE) for hot read paths; weigh write cost.
- JSONB GIN only if policy/config fields are actually queried on hot paths; not by default.
- Do NOT index every column; every index costs write amplification on append-heavy ledgers.

## High-volume tables (expected)
stock_movement, journal_line, audit_log, weighbridge_ticket, production_input/output/loss,
sales/purchase documents, outbox, idempotency_record. Plan yearly partitioning for ledgers/audit later
(native partitioning, no extension) when volume warrants [A: 1M movements/year NFR].

## Query and reporting
- Keyset pagination for ledgers/large lists; offset only for small admin lists.
- Filtering/sorting whitelisted per endpoint (P0.1 ADR-006).
- Aggregation reports via read views; heavy period reports via materialized views.
- REFRESH MATERIALIZED VIEW CONCURRENTLY requires a unique index [V: PG REFRESH MATERIALIZED VIEW].
- Reporting role read-only with statement_timeout; heavy reports run as jobs producing artifacts.
- EXPLAIN (ANALYZE, BUFFERS) for critical queries in CI/perf tests; pg_stat_statements enabled.
- Connection pooling: app SQLAlchemy pool sized to PG max_connections budget; no pgbouncer initially.
  If added later, transaction pooling breaks session-level SET/advisory session locks — use SET LOCAL
  and transaction-scoped advisory locks.
- No read replica initially; growth path: streaming replica for reporting (P0.1 D13).

## Measurement
p95 read <400ms, posting <800ms at 20 concurrent users [A NFR]. Load test on target host class.
Slow query log 500ms [A]. Index selection justified by measured plans, not guesswork.
