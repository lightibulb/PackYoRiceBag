# ADR-012: Background Processing — PostgreSQL Outbox + Job Queue, No Broker
Status: Accepted
Context: async needed for notifications/exports/reconciliation only; single host; low budget.
Options: PG queue (FOR UPDATE SKIP LOCKED); Celery+Redis; RQ; Dramatiq; in-process only.
Decision: transactional outbox + job table in PG; separate worker process from same codebase;
dispatcher polls with SKIP LOCKED [V]; consumer inbox dedup in-txn; table-driven scheduler;
advisory-lock singletons.
Rationale: zero new infrastructure; effectively-once inside one DB; broker adds ops cost with no
demonstrated need.
Consequences: poll latency ~0.5–2 s acceptable for non-critical work; critical work is never async.
Risks: queue throughput ceiling unmeasured [A]; table bloat → autovacuum tuning + retention job.
Revisit: sustained >50 jobs/s [A-threshold] or cross-host consumers → introduce broker via new ADR.
