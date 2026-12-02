# ADR-009: Transactions and Locking — READ COMMITTED + Explicit Ordered Row Locks
Status: Proposed (acceptance gated on concurrency proof suite)
Context: reservations/issues/batch consumption race; period-close race; duplicate commands.
Options: READ COMMITTED + FOR UPDATE; SERIALIZABLE everywhere; optimistic-only; queue-per-key.
Decision (direction): READ COMMITTED default; single-table key FOR UPDATE with post-lock predicate
re-check; canonical sorted multi-key lock order; advisory xact locks for series/singletons;
bounded retry on 40P01/40001 with idempotency keys; outbox + inbox dedup.
Rationale: primitives are documented PG behaviour [V]; SERIALIZABLE-everywhere adds retry storms
and cognitive load for one dev; optimistic-only cannot guard hot shared balances cheaply.
Consequences: D10 scenario suite (1–8) becomes a mandatory release gate on real PostgreSQL.
Risks: lock-ordering sufficiency and hot-row throughput are UNVALIDATED assumptions [A]; joined
locking reads forbidden by rule.
Revisit / acceptance condition: proof suite passes with concurrent connections and contention
benchmarks meet NFR targets; only then status → Accepted.
