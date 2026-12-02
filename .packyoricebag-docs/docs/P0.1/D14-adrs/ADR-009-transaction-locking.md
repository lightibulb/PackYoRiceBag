# ADR-009 — Transactions: READ COMMITTED plus targeted locks; SERIALIZABLE for close

**Status:** Proposed
**Date:** P0.1

## Context
Need strong consistency on financial and inventory paths without globally serialising the entire system.

## Options considered
- Fully SERIALIZABLE (SSI) across all transactions.
- READ COMMITTED globally.
- READ COMMITTED plus explicit row locks for hot rows, SERIALIZABLE only where needed.
- Eventual consistency.

## Decision
Default READ COMMITTED. `SELECT ... FOR UPDATE` on `stock_balance` and reservation rows. SERIALIZABLE for period close and financial-consistency reports. Idempotency keys on all mutating endpoints. Outbox for async work.

## Rationale
- Full SERIALIZABLE causes retry storms with no benefit for read-heavy endpoints.
- Full READ COMMITTED without locks is unsafe for stock and journal balance (mitigated by deferred trigger).
- Hybrid matches real access patterns.

## Consequences
- Positive: performant, safe where needed.
- Negative: developers must know which paths need explicit locking.
- Neutral: retry policy handles serialization failures.

## Risks
- Forgetting a lock in a new code path. Mitigation: integration tests per scenario in D10; code review checklist in D16.

## Revisit conditions
- Under 5 to 10x current load, if retries exceed thresholds, promote specific paths to SERIALIZABLE or move to advisory locks keyed by lot and warehouse.
