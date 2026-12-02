# D12 — Testing Strategy and Quality Gates (Python revision)

## Test locations

~~~text
apps/api/
├── src/packyoricebag/modules/<ctx>/tests/    # colocated unit tests
│   ├── domain/test_*.py
│   └── application/test_*.py
├── tests/
│   ├── unit/                                 # cross-module unit tests
│   ├── integration/
│   │   ├── <ctx>/test_*.py                   # Testcontainers Postgres
│   │   └── architecture/
│   │       ├── test_module_boundaries.py     # import-linter contracts
│   │       ├── test_org_isolation.py
│   │       └── test_immutability.py
│   ├── e2e/                                  # FastAPI TestClient full stack
│   │   ├── test_auth.py
│   │   └── test_purchase_receipt.py
│   ├── concurrency/
│   │   ├── test_S1_reservation_race.py
│   │   ├── test_S2_issue_race.py
│   │   ├── test_S3_multi_batch_consume.py
│   │   ├── test_S4_double_submit.py
│   │   ├── test_S5_event_redelivery.py
│   │   ├── test_S6_period_close_race.py
│   │   ├── test_S7_transfer_crash.py
│   │   └── test_S8_batch_crash.py
│   └── conftest.py

apps/web/
├── src/**/*.test.tsx                         # Vitest + Testing Library
└── tests/e2e/*.spec.ts                       # Playwright
~~~

## Test kinds

- **Unit (domain).** Pure functions, value objects. No DB, no HTTP.
  Runs in `< 5 s` for the whole domain test suite.
- **Unit (application).** Commands with fake ports. Only where the fake
  is trivially correct.
- **Integration.** Real Postgres via Testcontainers-python. Migrations
  applied at container start. Each test gets a fresh schema or a
  transaction rolled back at teardown. Verifies repository behaviour and
  DB constraints.
- **E2E.** `httpx.AsyncClient` or `TestClient` against a fully-assembled
  FastAPI app with Testcontainers Postgres. Exercises auth,
  idempotency, error mapping.
- **Concurrency.** S1 through S8 from P0.1 D10. Uses `threading` for
  concurrent requests against a real Postgres.
- **Frontend component.** Testing Library against a single feature or
  component. Mocks the api-client.
- **Frontend E2E.** Playwright against a running staging deployment.

## Real Postgres, not SQLite or mocks

Must use a real PostgreSQL 16 container:

- Any constraint test (deferred balanced journal, negative stock,
  immutability, `FOR UPDATE` locking, atomic reservation).
- Any migration test.
- Any concurrency test (S1 through S8).
- Reconciliation tests (stock balance vs movement sum, trial balance
  vs journal totals).

Mocks are never acceptable for these.

## Mandatory ERP tests

The twelve acceptance-blocking tests from P0.2 v1 (double-entry
balance, inventory reconciliation, negative-stock prevention, ownership
separation, mass balance, joint-product allocation sums to input cost,
idempotent document submit, concurrent reservations, fiscal-period
restriction, audit immutability, org isolation, lock ordering) remain
required. Each is realised as a pytest test file named under
`tests/integration/` or `tests/concurrency/` with the same
identifiers (`S1_...` through `S8_...`).

## Fixtures and seed data

- **Fixtures** in `db/fixtures/*.json` — static input data used by
  tests.
- **Seeds** in `db/seeds/*.py` — idempotent scripts populating
  reference data. Run via `make seed`.
- **Factories** in `apps/api/src/packyoricebag/shared/testing/factories/`
  — produce valid default instances. No direct DB writes; DB setup
  happens via a repository or explicit fixture loader.

## Quality gates

### Local (before opening a PR)

- `make lint` — runs `ruff check` and `ruff format --check` on all
  Python; runs `pnpm --filter web lint` for the frontend.
- `make typecheck` — runs `mypy --strict` on all Python packages; runs
  `pnpm --filter web typecheck` (`tsc --noEmit`).
- `make test-unit` — pytest unit tests.
- `make test-integration` — pytest integration tests (requires Docker).
- `make test-web` — Vitest frontend tests.
- `make build` — builds Docker images (verifies Dockerfile correctness).

### CI (must pass on every PR)

All local gates plus:

- `make import-linter` — module boundary tests pass.
- `make migrate-check` — a fresh database created from Alembic
  migrations succeeds and matches the SQLAlchemy model autogenerate
  diff (no drift).
- `make openapi-check` — backend-generated OpenAPI matches the
  committed `apps/web/src/api/openapi.json`.
- `make test-e2e-api` — API E2E tests pass.
- `make audit` — `pip-audit` and `pnpm audit` report no high/critical
  vulnerabilities.
- `docker build` succeeds for `apps/api` and `apps/web`.
- **Coverage gate:** `apps/api` overall ≥ 80 % line coverage;
  `domain/` and `application/` folders per module ≥ 85 %.
  `pyorice-common` ≥ 95 %.
- `bandit -r apps/api/src -ll` — no high/medium findings.

### Pre-release (manual, per release)

- Frontend E2E on staging: `make test-e2e-web`.
- Manual smoke: create purchase receipt, post, verify journal; run
  production batch, verify inventory; close period, reopen.
- Backup verification: restore a nightly backup into a scratch DB.
- The 12 mandatory ERP tests are confirmed present and passing.

### What never happens

- A coding agent may not claim tests passed without having executed
  them. Failed tests are reported as failed.
- A test may not be deleted or skipped to make CI green. Skip requires
  an ADR-style note in the PR and an entry in OPEN_ISSUES.md.
