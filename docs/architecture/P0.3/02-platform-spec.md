# D2. Database Platform Specification

## PostgreSQL version strategy
Recommendation [R]: PostgreSQL 17 pinned (ADR-DB-001 Accepted via P0.F) if host
requires it. PostgreSQL 18 exists but is NOT chosen initially (newer major, less soak time for a
solo-dev ERP). Final pin recorded in STATUS before P0.4. Dev, CI, and production MUST run the same
major version. Minor versions patched promptly.

Support policy [V]: PostgreSQL community supports each major for 5 years (PostgreSQL Versioning
Policy). Plan upgrades before EOL; test on a restored copy first. Upgrade approach: logical dump/
restore or pg_upgrade on a staging clone; never in-place untested. Cite: PostgreSQL Versioning Policy.

## Extensions (justified, minimal)
| Extension | Initial? | Justification |
|---|---|---|
| pg_stat_statements | YES | query performance observability (P0.1 D13); contrib, low cost |
   Provisioning requires BOTH shared_preload_libraries (server restart) AND CREATE EXTENSION (database DDL). See P0.F1/07-pg-stat-statements-provisioning.md.
| pgcrypto | NO | Argon2id in app; no DB-side crypto need |
| uuid-ossp | NO | UUIDv7 generated in app (P0.1 rule 7) |
| pg_trgm | NO | fuzzy search only if measured need; deferred |
| btree_gist / PostGIS / Timescale | NO | no demonstrated requirement |

Native partitioning used later for ledgers (no extension). No extension added without ADR.

## Configuration principles (initial low-cost host)
- shared_buffers ~25% RAM; effective_cache_size ~50-75% RAM [A - tune to host].
- work_mem conservative (few MB) to avoid multiplicative blowup under concurrency [A].
- max_connections budgeted: app pool size + overflow + worker + reporting + headroom.
- statement_timeout: app role moderate (e.g., 30s [A]); reporting role shorter (e.g., 30s [A]);
  migration role longer or disabled.
- idle_in_transaction_session_timeout set (e.g., 60s [A]) to kill leaked long transactions.
- log_min_duration_statement 500ms [A]; log_lock_waits on; deadlock_timeout 1s [A].
- timezone UTC; DateStyle ISO; bytea_output hex; default_transaction_isolation read committed.
- Autovacuum tuned for append-only ledgers (insert-heavy) and balance tables (update-hot).

## Deployment topology
One database per installation; multiple schemas in one DB; shared DB with org_id/branch_id isolation.
Reject database-per-org initially (ops cost, cross-org reporting complexity, migration fan-out).

| Option | Isolation | Ops | Backup | Query complexity | Scaling | Verdict |
|---|---|---|---|---|---|---|
| one DB, one schema | weak boundaries | simplest | simple | low | vertical | reject (no module fences) |
| one DB, multi-schema | logical fences + app auth | simple | single dump | low | vertical + replica later | ADOPT |
| DB-per-org | strongest | high | per-org fan-out | cross-org hard | horizontal | reject initially |

Verified doc references: PG 17 DDL Schemas; Transaction Isolation; Explicit Locking; Row Security;
CREATE CONSTRAINT TRIGGER; ALTER TABLE NOT VALID/VALIDATE; CREATE INDEX CONCURRENTLY;
REFRESH MATERIALIZED VIEW CONCURRENTLY; WITH RECURSIVE; numeric/date-time types.
