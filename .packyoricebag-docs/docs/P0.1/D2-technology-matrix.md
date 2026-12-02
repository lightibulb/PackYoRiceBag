# D2 — Technology Decision Matrix

Scores are ordinal: **● strong · ◐ adequate · ○ weak**. "Ops cost" = ongoing operational and cognitive cost for a solo developer.

## Backend language and framework

| Option | Fit | Ops cost | Ecosystem (accounting, PDF, i18n) | Hireability | Verdict |
|---|---|---|---|---|---|
| **Python 3.12 + FastAPI** | ● | ● | ● | ● | **RECOMMENDED** |
| Python + Django + DRF | ◐ | ◐ | ● | ● | viable; heavier than needed |
| Python + Litestar | ◐ | ◐ | ◐ | ◐ | newer, smaller ecosystem |
| TypeScript + Fastify | ● | ● | ● | ● | viable alternative |
| TypeScript + NestJS | ● | ◐ | ● | ● | extra DI ceremony, no solo benefit |
| Go + Chi/Echo | ◐ | ● | ○ | ◐ | only if perf pressure proven |
| Java + Spring Boot | ● | ○ | ● | ◐ | over-engineered for solo + low infra |
| .NET 8 | ● | ◐ | ● | ◐ | viable; Linux ops mature |

**Decision:** **Python 3.12+ + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (sync) + Alembic**.

Why Python:

- `decimal.Decimal` is native. No library risk for the money and quantity arithmetic that dominates an ERP.
- `SQLAlchemy 2.0` typed declarative models give the same type safety as Drizzle with more maturity.
- `Pydantic v2` (Rust-backed) generates OpenAPI automatically and matches Zod's role.
- `pytest + hypothesis + testcontainers-python` is the strongest testing stack across any ecosystem for this domain.
- `ruff` gives lint + format in one fast binary.

Why not Django:

- Django ORM + Django admin are excellent for CRUD apps, weaker for the fine-grained ledger and concurrency control P0.1 D9–D10 require.
- Django migrations are harder to hand-edit for triggers, which we need (journal balance, stock movement, immutability).
- FastAPI gives us explicit control over transactions with SQLAlchemy's `Session` API.

Why sync, not async:

- Sync SQLAlchemy has no greenlet issues, no session context pitfalls, and simpler transaction boundaries.
- Sync FastAPI routes run in a thread pool (default 40 threads); 30 concurrent users is well inside that.
- Financial workflows benefit from a synchronous mental model where the transaction boundary is obvious in the code.
- Only the worker process is async (required by `procrastinate`), and that process is isolated.

## Frontend framework

Unchanged from prior decision.

| Option | Fit | Bundle size | Verdict |
|---|---|---|---|
| **React 18 + Vite + Tailwind + shadcn/ui** | ● | ● | **RECOMMENDED** |
| Vue 3 + Vite | ● | ● | viable; smaller ERP-grid ecosystem |
| SvelteKit | ● | ● | fewer pre-built ERP components |
| HTMX + server-rendered | ◐ | ● | weaker for complex grids/printing |
| Angular | ● | ○ | over-kill |

**Decision:** React 18 + Vite + TypeScript (strict) + TanStack Query + TanStack Table + shadcn/ui + React Hook Form + Zod + Tailwind CSS + `react-pdf`.

## Database

Unchanged from prior decision. **PostgreSQL 16+**, single logical database, single instance in v1.

Required features:

- `numeric(18,6)` for quantities, `numeric(20,6)` for money.
- Deferrable constraint triggers for balanced-journal enforcement.
- Row locking (`SELECT ... FOR UPDATE`) for stock balance updates.
- `LISTEN/NOTIFY` for cache invalidation.
- Materialised views for reporting.

## ORM and data access

| Option | Fit | Verdict |
|---|---|---|
| **SQLAlchemy 2.0 (sync) + Alembic** | ● | **RECOMMENDED** |
| SQLModel | ◐ | convenient but couples Pydantic and SQLAlchemy models |
| Django ORM | ◐ | requires Django; migration flexibility weaker |
| Tortoise ORM | ◐ | async-first, wrong for sync API |
| Raw SQL | ◐ | loses typing on a large schema |

**Decision:** **SQLAlchemy 2.0** (sync) with typed `Mapped[]` declarative models; **Alembic** for migrations. Complex reports may use `text()` with parameters. A generic repository base class is forbidden (see P0.2 D4).

## Migrations

**Decision:** **Alembic**. Autogenerate is a starting point, never the final migration. Every migration is hand-reviewed. Migrations are forward-only in production; rollback is restoration from backup plus a compensating forward migration.

## API architecture

**Decision:** REST + JSON, OpenAPI 3.1 auto-generated from Pydantic schemas, versioning in URL (`/api/v1/...`). No GraphQL, no gRPC.

The generated OpenAPI is committed to `apps/web/src/api/openapi.json` on every backend build; the frontend runs `openapi-typescript` to produce `apps/web/src/api/types.gen.ts`. No shared hand-written contracts.

## Authentication

| Option | Fit | Verdict |
|---|---|---|
| **Opaque session cookie (httpOnly, Secure, SameSite=Lax)** | ● | **RECOMMENDED** |
| JWT access + refresh | ◐ | unnecessary for same-origin SPA |
| OAuth/OIDC | ○ for v1 | deferred |

**Decision:** Session-based auth with opaque session IDs stored in PostgreSQL. Argon2id for password hashing (`argon2-cffi`). CSRF header matched to session-stored token.

## Background processing

| Option | Extra infra | Verdict |
|---|---|---|
| **Outbox table + custom worker drain** | none (Postgres) | **RECOMMENDED for transactional events** |
| **`procrastinate`** | none (Postgres) | **RECOMMENDED for scheduled jobs** |
| `arq` | Redis | reject |
| `saq` | Redis | reject |
| Celery | Redis or RabbitMQ | reject |
| Dramatiq | Redis or RabbitMQ | reject |

**Decision:** Two mechanisms, one Postgres instance:

1. **Transactional outbox** (`outbox` table) for domain events emitted by commands. A worker loop drains it with `SELECT ... FOR UPDATE SKIP LOCKED`.
2. **`procrastinate`** for scheduled jobs (cron: nightly reconciliation, backup trigger, period-close helpers) and delayed retries.

No Redis, no RabbitMQ, no broker.

## Caching

**None at v1.** In-process LRU for reference data only (chart of accounts, product catalogue, tax rules) with explicit invalidation via Postgres `LISTEN/NOTIFY`. Revisit only when a measured bottleneck appears.

## File and document storage

Local filesystem under `$DATA_DIR/uploads/` with content-hash filenames, behind a `BlobStore` port so S3-compatible storage can be swapped in later. Generated PDFs cached by content hash.

## Testing

| Layer | Tool |
|---|---|
| Unit (domain, value objects) | pytest |
| Integration (module + Postgres) | pytest + testcontainers-python |
| Contract (API) | pytest + httpx against a live app |
| E2E | Playwright (against frontend) |
| Property-based | hypothesis |
| Coverage | coverage.py |
| Load (post go-live) | k6 |

## Lint, format, typecheck

- **ruff** — lint + format (replaces black + flake8 + isort + pyupgrade).
- **mypy --strict** — static type checking.
- **import-linter** — module boundary contracts (P0.2 D6).
- **bandit** — security lint (run in CI).
- **pip-audit** — dependency vulnerability scanning.

## CI/CD

**Decision:** GitHub Actions. Pipeline: ruff → mypy → pytest unit → pytest integration (Testcontainers) → build → container image → deploy to staging → smoke → manual promote to prod.

## Deployment target

**Decision:** Single VPS (Hetzner CX22 class or similar) running Docker Compose: `app` (uvicorn + static frontend), `worker` (procrastinate + outbox drain + cron), `postgres`, `caddy`. Nightly `pg_dump` to encrypted off-box storage.

Full deployment details in D13.
