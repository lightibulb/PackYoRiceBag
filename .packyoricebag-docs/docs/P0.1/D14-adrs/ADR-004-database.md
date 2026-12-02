# ADR-004 — Database: PostgreSQL 16 or later

**Status:** Accepted
**Date:** P0.1

## Context
Need: real transactions, deferrable constraints, row locks, JSONB for flexible config, `numeric` for exact arithmetic, materialised views, LISTEN/NOTIFY, and a queue that does not require Redis.

## Options considered
PostgreSQL 16 or later; MySQL 8; SQLite; MS SQL.

## Decision
PostgreSQL 16 or later. Single logical database, single instance in v1.

## Rationale
- Only option satisfying **all** of: deferrable constraint triggers (journal balance at commit), `SELECT ... FOR UPDATE` row locks (stock), `numeric` arbitrary precision, JSONB (config), LISTEN/NOTIFY (cache invalidation), and pg-boss (queue without extra infra).
- MySQL weaker on deferrable constraints; SQLite lacks adequate row-locking for concurrent writes; MS SQL licensing cost.

## Consequences
- Positive: single dependency, mature, rich features.
- Negative: VPS must run it; backup and restore discipline needed.
- Neutral: SQL dialect is Postgres-specific; ORM is expected to allow raw SQL for reports.

## Risks
- Single-instance DB is a single point of failure. Mitigation: nightly backups plus documented 30-min restore.
- Long-term: move to managed Postgres when RTO/RPO need to improve.

## Revisit conditions
- If sustained write throughput exceeds a single instance, move to managed Postgres with replicas before considering sharding.
