# D2. Technology Decision Matrix

Selection criteria (ordered): correctness support > single-developer maintainability >
low-cost operation > Termux/low-RAM compatibility > ecosystem maturity > popularity.
User's stated lean (FastAPI / React+TS / PostgreSQL / SQLAlchemy / Alembic) was evaluated,
not assumed; it survives scrutiny with the qualifications below.

## Decision matrix
| Area | Chosen [R] | Realistic alternatives | Why chosen | Disadvantages accepted | Ops requirement | Validation flag |
|---|---|---|---|---|---|---|
| Backend | Python 3.12+ / FastAPI (sync endpoints) | Django+DRF; NestJS | Pydantic validation at edge; OpenAPI generated; Decimal-friendly; excellent SQLAlchemy fit; low ceremony for one dev. Django's admin is not an ERP UI and its ORM gives less explicit locking control; NestJS adds a second language ecosystem. | Auth, admin, RBAC assembled manually; async pitfalls avoided by rule (below). | 1 uvicorn process, 1–2 workers; ~200–400 MB RAM [A] | Pin exact Python 3.12.x vs 3.13 after dependency check |
| DB access mode | SQLAlchemy 2.0 **synchronous** sessions; FastAPI `def` endpoints (threadpool) | Async SQLAlchemy/asyncpg | Explicit transactions and `SELECT FOR UPDATE` semantics are simpler and safer synchronously; avoids greenlet/async-session bugs in AI-generated code. | Threadpool ceiling (~40 concurrent handlers default) — fine for ≤40 users [A]. | Pool size + overflow budgeted against PG max_connections | Load test at 20–40 users (NFR) |
| Frontend | TypeScript + React 18 + Vite SPA; TanStack Query; TanStack Table; react-hook-form + Zod; Tailwind CSS | Next.js; Vue/Nuxt; SvelteKit | Internal ERP: no SEO/SSR need; static build served by Caddy = zero Node runtime in production; Vite runs in Termux; TS types generated from OpenAPI. | Client-side bundle size; manual route-level code splitting. | Static files only | Urdu/RTL requirement [O] may affect component choice — keep i18n-ready |
| Database | PostgreSQL 16 or 17 | MySQL/MariaDB; SQLite | Deferrable constraint triggers (journal balance), row locks + SKIP LOCKED (queue, reservations), partial/expression indexes, NUMERIC, mature JSONB. MySQL lacks deferrable constraints; SQLite single-writer is unfit for concurrent ERP. | Heavier than SQLite; needs backup discipline. | 1 instance; 1–2 GB RAM budget [A]; runs natively in Termux | Pin 16 vs 17 to match production host; identical major version dev/CI/prod |
| ORM | SQLAlchemy 2.0 (typed mapped classes) | Django ORM; raw SQL only | Unit-of-work, explicit flush/lock control, named intent repositories; raw SQL escape hatch for reports. | Learning curve; implicit behaviours must be fenced (`lazy="raise"` rule, file 16). | none extra | — |
| Migrations | Alembic | Flyway; manual SQL | Native SQLAlchemy pairing; branch/merge support. Autogenerate misses triggers/constraints → mandatory hand-review rule (file 16). | Autogenerate is not trustworthy alone. | Runs in CI + deploy step | Constraint-trigger migrations must ship with proof tests |
| API | REST/JSON, OpenAPI 3.1, resource nouns + explicit command sub-resources | GraphQL; gRPC; tRPC | Command endpoints model document transitions honestly; OpenAPI → TS client; cache/authorization simple. | More endpoints than GraphQL for screens; accepted. | none extra | — |
| Auth | Server-side sessions in PG; HttpOnly SameSite=Lax cookie; CSRF token; Argon2id | JWT access+refresh; Keycloak/Auth0 | Instant revocation, no token-refresh machinery, one first-party SPA gains nothing from JWT. Keycloak = extra service + RAM for one dev. | Session table lookups (cheap, indexed); sticky nothing needed (single app). | sessions table | Argon2 parameters tuned for host RAM [A] |
| Background jobs | PostgreSQL job table + outbox; worker loop with `FOR UPDATE SKIP LOCKED`; in-worker scheduler | Celery+Redis; RQ; Dramatiq; APScheduler-only | SKIP LOCKED is documented PG behaviour [V]; zero new infrastructure; jobs share DB transactions with inbox dedup → effectively-once. | Poll latency (~0.5–2 s) [R]; throughput ceiling unmeasured [A]. | 1 worker process | Throughput test; revisit broker at measured threshold (ADR-012) |
| Caching | None distributed. In-process TTL cache ONLY for read-mostly reference data (≤60 s TTL), never for stock/financial reads | Redis | No demonstrated need; stale stock reads are a correctness hazard. | Multi-worker staleness up to TTL on reference data only — accepted. | none | — |
| File storage | Local volume, content-addressed filenames + DB metadata; storage port interface | S3-compatible object storage from day 1 | Cheap, simple; port allows later R2/B2 adapter without domain changes. | Volume must be in backup scope; single-host coupling. | volume + backup | Offsite replication target [O] cost |
| Testing | pytest + real PostgreSQL (local instance in Termux; service container in CI); hypothesis for ledger/mass-balance properties; Playwright E2E; Vitest+RTL frontend | SQLite-backed tests | SQLite cannot verify PG locking/trigger behaviour — forbidden for invariant tests (file 16). | CI needs PG service; Termux uses native PG. | local PG cluster | — |
| CI/CD | GitHub Actions (lint, type-check, tests vs PG, frontend build, migration dry-run) + deploy over SSH | Self-hosted runners; local-only | Free tier sufficient; compensates for Termux's no-Docker limit. | Deploy secrets management needed. | repo secrets | — |
| Deployment | Docker Compose on ONE host: Caddy + app + worker + PG. Host = small VPS OR on-prem mini-PC | PaaS (Render/Fly); Kubernetes | ~€4–8/month VPS class [A-estimate]; identical compose file works on-prem. Pakistan connectivity/power reliability at the mill is [O] and decides the profile. | Single host = single failure domain; mitigated by backups + restore drill. | 2 vCPU / 4 GB class [A] | FIELD VALIDATION: mill internet uptime, load-shedding, UPS (ADR-013 Proposed) |

## Recommended stack (single line)
Python 3.12 + FastAPI (sync) + SQLAlchemy 2.0 + Alembic + PostgreSQL 16/17 +
React/TS/Vite SPA + Caddy + PG-backed worker/outbox + pytest/Playwright + GitHub Actions +
Docker Compose single host.

## Explicitly deferred tech decisions
- Exact PG major version pin (match host). 
- Multi-currency (columns exist; FX rate engine deferred; export USD sales [O]).
- MFA/TOTP (proposed, phase 2).
- PG Row-Level Security as defense-in-depth (ADR-014 sub-decision, Deferred).
- Read replica for reporting (growth path only).
