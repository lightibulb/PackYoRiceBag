# D3 — Directory Responsibility Guide

For each significant directory: what it is for, what belongs, what must
never be placed there, who may read it, whether it is runtime code.

## apps/api (backend runtime)

- **Responsibility:** HTTP API, all bounded contexts, worker entrypoint,
  database access, all business logic.
- **Belongs:** module domain/application/infrastructure/http code;
  composition root; shared kernel; infra adapters (db, pg-boss, blob store,
  mailer, pdf); entrypoints `api-server.ts`, `worker.ts`, `migrate.ts`;
  unit tests colocated with modules; integration and E2E tests under
  `tests/`.
- **Never belongs:** React code, direct filesystem access outside the
  declared `infra/blob-store` port, secrets, tests that require a real
  external service other than the configured Postgres container.
- **Who may import:** `apps/web` may import only from `packages/contracts`
  and `packages/primitives` (never from `apps/api`).
- **Runtime:** yes.

## apps/web (frontend runtime)

- **Responsibility:** single-page application served as static assets.
- **Belongs:** pages, features, UI components, api client, query client,
  auth context, permission-gated UI, form validation schemas that reuse
  `packages/contracts`.
- **Never belongs:** business logic (moisture formulas, katoti, cost
  allocation, journal generation), direct database access, monetary
  arithmetic that affects stored values, PII beyond what the logged-in
  user is authorised to see.
- **Who may import:** nothing outside its own source plus `packages/contracts`
  and `packages/primitives`.
- **Runtime:** yes.

## packages/primitives

- **Responsibility:** shared value types used by both api and web: Money,
  Qty, Percent, Currency, UnitOfMeasure-enum, DomainError base, Result,
  Id generators, DateOnly and DateTime helpers, Page and Cursor types.
- **Belongs:** tiny, stable, dependency-free (except `decimal.js`) types
  with **no** rice-mill business rules and **no** framework types.
- **Never belongs:** any rice-mill formula, any domain entity, any
  database type, any Fastify or React import.
- **Who may import:** `apps/api`, `apps/web`, `packages/contracts`.
- **Runtime:** yes.

## packages/contracts

- **Responsibility:** Zod schemas and derived TS types for API request
  and response payloads, one folder per bounded context.
- **Belongs:** Zod schemas that describe DTOs, error envelope, Page and
  Cursor shapes if not in primitives.
- **Never belongs:** business logic, DB schema, Fastify route handlers,
  React components.
- **Who may import:** `apps/api` (http layer to build schemas; application
  layer if a use case DTO matches), `apps/web` (forms, api client).
- **Runtime:** yes.

## db/migrations

- **Responsibility:** forward-only SQL that produces the runtime schema.
- **Belongs:** drizzle-kit generated SQL plus hand edits for deferred
  triggers, immutability triggers, and indexes. One migration per change.
- **Never belongs:** seed data, sample rows, business logic in SQL beyond
  trigger invariants explicitly required by P0.1 (journal balance
  deferred trigger, stock balance movement trigger, immutability triggers).
- **Who may import:** nothing. Migrations are executed, not imported.
- **Runtime:** no (executed at deploy).

## db/seeds

- **Responsibility:** idempotent seed scripts that populate reference data
  (chart of accounts template, UoMs, default tax categories, demo data).
- **Belongs:** TypeScript seed scripts executed via `scripts/seed.sh`.
- **Never belongs:** production data of any real customer.
- **Who may import:** `apps/api` internals **only** via module public
  `index.ts`.
- **Runtime:** no.

## db/fixtures

- **Responsibility:** static JSON fixtures used by tests (paddy samples,
  QC parameter definitions, sample contracts).
- **Belongs:** JSON files loaded by integration and E2E tests.
- **Never belongs:** anything referenced from production code.
- **Who may import:** test files only.
- **Runtime:** no.

## docs/

See D11 for the full layout and maintenance rules. In short: this is the
authoritative place for decisions, procedures, and module documentation.
It is never a dumping ground.

## infra/

- **Responsibility:** deployment artifacts — Compose files, Caddyfile.
- **Belongs:** deployment descriptors, systemd units if needed.
- **Never belongs:** secrets; runtime config; application code.
- **Who may import:** nothing.
- **Runtime:** deployed, not imported.

## scripts/

- **Responsibility:** developer-facing automation.
- **Belongs:** shell and Node scripts referenced by `package.json`,
  CI, or runbooks.
- **Never belongs:** business logic; anything run in production request
  paths.
- **Runtime:** no.

## .github/workflows

- **Responsibility:** CI/CD.
- **Belongs:** action definitions referenced by runbooks and CI badge.
- **Never belongs:** secrets (use GitHub Secrets).
- **Runtime:** no.

## Root files

- `README.md` — 1-minute orientation plus a link map.
- `package.json` — root scripts only (`dev`, `lint`, `typecheck`,
  `test:unit`, `test:integration`, `test:e2e`, `build`, `db:migrate`,
  `db:seed`). No dependencies at root except tooling.
- `pnpm-workspace.yaml` — `apps/*`, `packages/*`.
- `tsconfig.base.json` — strict compiler options inherited by all packages.
- `.nvmrc` — pins Node 22 LTS.
- `.env.example` — required env keys with placeholders and comments.
