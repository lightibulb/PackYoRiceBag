# D1 — P0.1 Decision Extraction (Python revision)

P0.1 is the architectural authority. The following decisions constrain
repository and coding standards. They are not re-litigated here.

## Technology stack (from P0.1 D2 / ADR-002 / ADR-003 / ADR-004 / ADR-011)

| Concern | Decision | ADR |
|---|---|---|
| Backend runtime | Python 3.12+ | ADR-002 |
| Backend framework | FastAPI | ADR-002 |
| Backend validation | Pydantic v2 | ADR-002 |
| Backend ORM | SQLAlchemy 2.0 (sync) | ADR-002 |
| Backend migrations | Alembic | ADR-002 |
| Decimal handling | `decimal.Decimal` wrapped in `Money`/`Qty` | P0.2 D7 |
| Type checking | mypy --strict | P0.2 D8 |
| Lint / format | ruff | P0.2 D8 |
| Dependency management | uv | P0.2 D8 |
| Frontend framework | React 18 + Vite + TS | ADR-003 |
| Frontend data fetching | TanStack Query | ADR-003 |
| Frontend tables | TanStack Table | ADR-003 |
| Frontend forms | React Hook Form + Zod | ADR-003 |
| Frontend component primitives | shadcn/ui + Tailwind | ADR-003 |
| Database | PostgreSQL 16+ | ADR-004 |
| Migrations | Alembic, forward-only | ADR-002 |
| Background processing | Outbox + procrastinate | ADR-011 |
| Cache | None at v1 | D2 |

## Application architecture (from P0.1 ADR-001 / ADR-005)

- **Style:** modular monolith.
- **Internal structure:** DDD bounded contexts, each with a hexagonal
  ports-and-adapters edge.
- **Layer order:** domain, application, infrastructure, http.
  Not every module needs every layer (see D4).
- **Cross-module calls:** only through the module's `__init__.py`
  public surface (`__all__`). No cross-module SQL, no cross-module
  infrastructure imports, no cross-module repository access.
- **Asynchronous cross-module:** transactional outbox.
- **Synchronous critical cross-module:** application ports called
  inside the source transaction (`InventoryPort.receive`,
  `PostingPort.post`).

## Bounded contexts (from P0.1 D5)

Fourteen contexts. Directory names use snake_case for Python:

| Context name | Python package |
|---|---|
| IAM | `iam` |
| Organisation and Administration | `org_admin` |
| Master Data | `master_data` |
| Procurement | `procurement` |
| Weighbridge and Quality Control | `weighbridge_qc` |
| Inventory and Warehousing | `inventory` |
| Production and Processing | `production` |
| Cost Accounting | `cost_accounting` |
| Sales and Distribution | `sales` |
| Financial Accounting | `finance` |
| Tax and Compliance | `tax_compliance` |
| Reporting and Analytics | `reporting` |
| Document Management | `documents` |
| Notifications and Workflow | `notifications` |

## API conventions (from P0.1 D11 / ADR-006)

- Base path `/api/v1/`, kebab-case plural resources.
- REST + JSON. OpenAPI 3.1 auto-generated from Pydantic schemas.
- Cursor pagination by default; sparse fields; filtering via
  `filter[field][op]` syntax.
- `Idempotency-Key` header required on all mutating endpoints.
- Error body shape: `{ error: { code, message, details?, traceId } }`.
- Frontend TypeScript types are **generated** from the OpenAPI spec;
  there is no hand-written contracts package.

## Authentication and authorisation (from P0.1 D11 / ADR-010)

- Session cookie: opaque, httpOnly, Secure, SameSite=Lax.
- CSRF header for cookie-authenticated mutations.
- Argon2id via `argon2-cffi`.
- RBAC: `resource:verb` permission strings per organisation.
- Two-role separation of duties required for financial postings.

## Transactions and concurrency (from P0.1 D10 / ADR-009)

- Default isolation: READ COMMITTED.
- Stock balance writes: `SELECT ... FOR UPDATE`; reservations via atomic
  `UPDATE ... WHERE available >= :qty RETURNING`.
- Period close: SERIALIZABLE + advisory lock.
- Journal balance: deferred constraint trigger + application assertion.
- Outbox + idempotency key + retry policy on SQLSTATE `40001` and `40P01`.

## Testing stack (from P0.1 D2 / D12)

- pytest for unit and integration.
- pytest-asyncio only for worker tests.
- testcontainers-python for Postgres in integration tests.
- hypothesis for property-based tests.
- Playwright for frontend E2E.
- coverage.py for coverage.
- k6 post-go-live.

## Deployment (from P0.1 D13 / ADR-012)

- Single VPS, Docker Compose: `caddy`, `app`, `worker`, `postgres`.
- Nightly encrypted `pg_dump` to off-box storage.
- Migrations applied by a one-shot `alembic upgrade head` before
  app/worker start.

## Naming conventions fixed by P0.2

- Python packages and modules: snake_case.
- Python classes: PascalCase.
- Python functions and variables: snake_case.
- Constants: UPPER_SNAKE_CASE.
- DB tables: snake_case with module prefix (`inv_stock_movement`).
- API paths: kebab-case plural (`/purchase-receipts`).
- TS types/classes: PascalCase.
- TS functions and variables: camelCase.

## Conflicts, missing items, and provisional decisions

| Item | P0.1 status | P0.2 decision | Confidence |
|---|---|---|---|
| Python package manager | not stated | `uv` | high |
| Monorepo tooling | not stated | `uv` workspace (Python) + pnpm workspace (JS) + `Makefile` | high |
| Table naming | not stated | `<module_prefix>_<entity>` snake_case | high |
| Migration location | not stated | `apps/api/alembic/versions/` | high |
| API contract sharing | implied | Pydantic → OpenAPI → generated TS types | high |
| Shared value objects | implied | `packages/pyorice-common` | high |
| Posting rule resolution | D9 mentions PostingSpec | narrows to PostingIntent → PostingRule | medium — R-01 |
| Schema strategy | not stated | single Postgres schema, module prefixes | high |
| Async API routes | not stated | **sync routes only** (see ADR-002) | high |
