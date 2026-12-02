# D1. P0.1 Decision Extraction

P0.1 inspected (docs/architecture/P0.1). Repository design is derived from it; no
alternative stack is chosen.

| Area | P0.1 decision | ADR/status | Repository consequence |
|---|---|---|---|
| Style | modular monolith + selective DDD; no microservices/broker/Redis/k8s | 001 Accepted | one backend deployable + worker; module packages |
| Backend | Python 3.12 + FastAPI; sync def endpoints; SQLAlchemy 2.0 sync | 002 Accepted | backend/src/pyrb; async DB endpoints forbidden |
| Frontend | React 18 + TS + Vite; TanStack Query/Table; RHF+Zod; Tailwind; OpenAPI client | 003 Accepted | frontend static SPA; committed generated client |
| Database | PostgreSQL 16 or 17 (pin pending) | 004 Accepted | single Alembic history; schema-per-module; real-PG tests |
| Modules | 14 modules + platform kernel; owner-only writes | 005 Accepted | pyrb/modules/<name>; facade-only imports |
| API | REST /api/v1; kebab plural nouns; command sub-resources; problem+json; keyset; If-Match; Idempotency-Key | 006 Accepted | api/routes.py + schemas.py per module |
| Inventory | hybrid append-only ledger + transactional balances; zero drift | 007 Accepted | inventory service is sole quantity-write path |
| Finance | double-entry; deferred constraint trigger; posted immutability; reversal-only | 008 Accepted (proof gate) | finance facade sole journal-write path |
| Transactions | READ COMMITTED + ordered row locks; idempotency; outbox+inbox | 009 Proposed | tests/concurrency mandatory; acceptance gated |
| Auth | PG sessions; cookie+CSRF; Argon2id; RBAC module:action; org+branch scope; SoD | 010 Accepted | iam + platform session plumbing; scoped queries |
| ORM/migrations | SQLAlchemy 2.0; lazy=raise; named-intent repos; Alembic hand-reviewed; expand-contract | 011 Accepted | no generic repository; migration review gate |
| Background | PG outbox + job queue; worker same codebase; SKIP LOCKED; inbox dedup | 012 Accepted | pyrb/worker.py; module job handlers |
| Deployment | single-host Compose; profile C vs L undecided | 013 Proposed | infra/compose base + 2 provisional overrides |
| Tenancy | app-layer org/branch scoping; RLS deferred | 014 Accepted | scoped query services + negative-auth tests |
| Policies | Deduction/PriceBasis/Costing/Tax as effective-dated config | 015 Accepted principle; values Deferred | policy types in owning modules; seeds provisional |

All 32 P0.1 D16 constraints remain binding.

## P0.2 refinements (clarifications, not contradictions)
1. Platform VO scope narrowed: platform holds only generic VOs (Money, Quantity, ids,
   DateRange, errors, pagination). DeductionLine -> procurement; Ownership/StockDimensionTuple
   -> inventory. P0.1 R5 forbids rice-mill semantics in shared code.
2. Costing dependency direction: costing receives self-contained facts DTOs and never imports
   production/procurement/sales, breaking the cycle. Conceptual dependency becomes data contract.
3. ADR register: living register is docs/adr/; P0.1/adr is the historical founding set; promotion
   is a P0.3 task.
4. Conventions now fixed: DB tables singular snake_case; JSON fields snake_case end-to-end.

## Still open (flagged, not invented)
ADR-009 Proposed (concurrency proof gate); ADR-013 Proposed (deployment profile); PG major pin;
all P0.1 [O] policy values R-01..R-10, R-17, R-18, R-21, R-22; package name pyrb [A].
