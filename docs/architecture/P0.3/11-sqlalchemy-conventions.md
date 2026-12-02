# D11. SQLAlchemy Conventions (approved P0.1 ADR-011)

## Mapping
SQLAlchemy 2.0 declarative, typed Mapped/mapped_column. schema=<module> in __table_args__.
lazy="raise" on all relationships; explicit selectinload/joinedload only. Naming conventions from
platform.db metadata (Alembic-friendly). No native PG ENUM initially (TEXT+CHECK/lookup).

## Session lifecycle
Session per request via DI; expire_on_commit=False; autoflush=False (prevent surprise flushes);
explicit flush in repositories. Command handler opens session.begin() and is the ONLY committer.
Services/repos receive Session; never begin/commit/rollback. Worker job runner owns txn for async.
No module-level Session singletons; no sessions leaking across requests; no long-lived transactions.
Cite: SQLAlchemy 2.0 Session lifecycle / autoflush docs.

## Loading and N+1
No implicit lazy loads (lazy=raise). Explicit eager loading per query intent. Query services may use
Core/SQL views directly for reads (no aggregates for reads). Bulk ops via Core insert/update with
explicit RETURNING; avoid ORM row-by-row for large backfills.

## ORM vs Core
ORM for aggregate-pattern roots (P0.2 D4 list of 12). Core for reports, bulk backfills, materialized
view refresh, and record-pattern CRUD where no aggregate invariant exists. Repository named-intent
methods (lock_balance, open_items); NO generic IRepository<T>.

## Domain vs persistence
Aggregate pattern: pure domain class + ORM model + explicit repository mapping (12 roots only).
Record pattern: ORM model IS the record; application service enforces rules. Domain imports nothing
from SQLAlchemy/FastAPI. Application may use Session. API never imports infrastructure.

## Avoiding accidental writes
autoflush=False; read-only queries use no-autoflush Session; do not mutate detached ORM objects
expecting persistence; explicit repository write methods; immutability triggers as backstop.
