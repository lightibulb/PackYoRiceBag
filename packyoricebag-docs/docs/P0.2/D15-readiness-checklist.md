# D15 — Repository Readiness Checklist (Python revision)

P0.3 may begin only when all of the following are true.

## Repository

- [ ] Root `pyproject.toml` exists and defines the `uv` workspace
      (`apps/api`, `packages/pyorice-common`).
- [ ] Root `pnpm-workspace.yaml` exists and lists `apps/web`.
- [ ] `.python-version` pins Python 3.12+.
- [ ] `.nvmrc` pins Node 22 LTS.
- [ ] `Makefile` exposes `dev`, `lint`, `format`, `typecheck`,
      `test-unit`, `test-integration`, `test-web`, `test-e2e-api`,
      `test-e2e-web`, `build`, `migrate`, `seed`, `generate-openapi`,
      `import-linter`, `migrate-check`, `audit`.
- [ ] `.env.example` lists every required environment variable.
- [ ] `.gitignore` excludes `.venv`, `__pycache__`, `*.pyc`,
      `node_modules`, `.env`, `dist/`, `coverage/`, `htmlcov/`,
      `.ruff_cache/`, `.mypy_cache/`, `.pytest_cache/`.
- [ ] Root `README.md` opens with the 1-minute orientation and links
      into `docs/`.

## Packages

- [ ] `packages/pyorice-common` exists with `Money`, `Qty`, `Percent`,
      `Rate`, `Currency`, `UoM`, `Result`, `DomainError`, `BrandedId`,
      `Page`, `Cursor`.
- [ ] `packages/pyorice-common` depends only on the standard library.
- [ ] `packages/pyorice-common` has `pyproject.toml`, `mypy.ini`, and
      unit tests.

## Backend

- [ ] `apps/api/src/packyoricebag/` exists with the layout in D2/D4.
- [ ] `apps/api/src/packyoricebag/api/main.py` defines `create_app()`
      that boots a FastAPI app with `GET /healthz` and `GET /readyz`.
- [ ] `apps/api/src/packyoricebag/modules/` contains the fourteen
      module packages listed in D1.
- [ ] Every module has `__init__.py` with an `__all__` definition.
- [ ] `apps/api/src/packyoricebag/composition/` exists with
      `container.py`, `routes.py`, `event_handlers.py`.
- [ ] `apps/api/src/packyoricebag/shared/` contains only the categories
      listed in D7.
- [ ] `apps/api/src/packyoricebag/infra/db/base.py` imports every
      module's `models` package.
- [ ] `apps/api/alembic.ini` and `apps/api/alembic/env.py` are present.
- [ ] `apps/api/src/packyoricebag/worker.py` exists and boots a
      procrastinate worker.

## Frontend

- [ ] `apps/web` builds and produces a static bundle.
- [ ] `apps/web/src/api/openapi.json` exists (generated from backend).
- [ ] `apps/web/src/api/types.gen.ts` exists (generated from
      openapi.json).
- [ ] `apps/web/src/api/client.ts` exists and is the only file using raw
      `fetch`.
- [ ] A login page exists and works against `/api/v1/auth/login`
      (verified by a Playwright smoke test).

## Migrations and database

- [ ] `apps/api/alembic/versions/` exists; at least one migration
      creates the cross-cutting tables (`outbox`, `audit_log`,
      `idempotency_key`).
- [ ] A fresh database can be created from Alembic migrations and the
      schema-drift check passes.
- [ ] `db/seeds/default_chart_of_accounts.py` runs idempotently.
- [ ] `db/seeds/default_uoms.py` runs idempotently.

## Standards and enforcement

- [ ] `apps/api/ruff.toml` configures:
      - Ruff lint rules for pycodestyle, pyflakes, isort, bugbear,
        pyupgrade, and (critically) `TID` for banned relative imports.
      - A custom rule (or a CI grep) forbidding `async def` in
        `modules/*/http/routes/`.
      - A rule forbidding `from typing import Any` in
        `apps/api/src/packyoricebag/modules/`.
      - A rule forbidding `float` in type annotations for fields whose
        name ends in `_amount`, `_qty`, `_rate`, or `_percent`.
- [ ] `apps/api/mypy.ini` sets `strict = True`,
      `disallow_untyped_defs = True`,
      `warn_return_any = True`,
      `no_implicit_optional = True`.
- [ ] `apps/api/importlinter.ini` defines:
      - A layered contract within each module
        (`http -> application -> domain`, `infrastructure -> application -> domain`).
      - A forbidden contract: modules must not import each other's
        `domain`, `application`, `infrastructure`, or `http` directly.
      - A forbidden contract: only `composition/` may import two or
        more module `infrastructure` packages.
- [ ] `tests/integration/architecture/test_module_boundaries.py` runs
      `import-linter` contracts as a pytest test, so CI catches
      boundary erosion automatically.
- [ ] Pre-commit hooks (via `pre-commit`) run `ruff format`, `ruff check --fix`,
      and `mypy` on staged Python files.

## CI

- [ ] `.github/workflows/ci.yml` runs on every PR:
      ruff, mypy, pytest unit, pytest integration (Testcontainers),
      import-linter, migrate-check, openapi-check, frontend tests,
      docker build, pip-audit / pnpm audit.
- [ ] CI status is required for merge on `main`.

## Continuity

- [ ] `docs/PROJECT_STATUS.md` exists and reflects P0.3 as next.
- [ ] `docs/NEXT_TASK.md` exists and points to the first P0.3 task.
- [ ] `docs/OPEN_ISSUES.md` exists with R-01 through R-16 from P0.1
      D15 seeded.
- [ ] `docs/DECISIONS_INDEX.md` exists with ADR-001 through ADR-012
      from P0.1.
- [ ] `docs/modules/<module>.md` exists for each of the fourteen
      modules.

## Mandatory ERP tests present (may be skipped until implementation)

Each of the twelve acceptance tests from D12 exists as a pytest file
(possibly `@pytest.mark.skip` with a linked issue) at:

- `tests/concurrency/test_S1_reservation_race.py` through
  `test_S8_batch_crash.py`.
- `tests/integration/test_journal_balance.py`.
- `tests/integration/test_inventory_reconciliation.py`.
- `tests/integration/test_negative_stock.py`.
- `tests/integration/test_ownership_separation.py`.
- `tests/integration/test_mass_balance.py`.
- `tests/integration/test_joint_product_allocation.py`.
- `tests/integration/architecture/test_org_isolation.py`.
- `tests/integration/architecture/test_immutability.py`.

Each skipped test links to a P0.3+ task in NEXT_TASK.md or an item in
OPEN_ISSUES.md.

## Sign-off

- [ ] Human operator has reviewed this checklist and confirmed every
      item is either true or tracked in OPEN_ISSUES.md with an owner
      and a target phase.

When all above are true, P0.3 may begin.
