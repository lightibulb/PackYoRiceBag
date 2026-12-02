# ADR-004: Database — PostgreSQL
Status: Accepted
Context: need deferrable constraint triggers, row locking + SKIP LOCKED, NUMERIC precision,
partial indexes, JSONB for policy configs; low-cost single instance; Termux-native availability.
Options: PostgreSQL 16/17; MySQL/MariaDB; SQLite.
Decision: PostgreSQL (pin 16 or 17 to match host; identical major version dev/CI/prod).
Rationale: only candidate providing all required integrity mechanisms natively [V-documented];
MySQL lacks deferrable constraints; SQLite single-writer unfit for concurrent ERP.
Consequences: PG-specific features are now load-bearing — DB portability is explicitly abandoned.
Risks: version pin mismatch drift → CI checks; hosting provider PG version [O] → confirm at deploy.
Revisit: only if hosting constraints make PG impossible (no current indication).
