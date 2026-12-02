# Python pivot note (applies to P0.2)

P0.2 was originally authored against a TypeScript + Fastify backend.
The pivot to Python + FastAPI changes these P0.2 sections:

- **D1** — rewritten.
- **D2** — rewritten (Python backend tree; frontend unchanged).
- **D3** — the directory purposes are the same; the `apps/api`
  sections now describe Python packages, not TS packages. Read `index.ts`
  as `__init__.py`, `apps/api/src/modules/` as
  `apps/api/src/packyoricebag/modules/`, `application/commands/*.ts`
  as `application/commands/*.py`, etc.
- **D4** — rewritten.
- **D5** (frontend) — unchanged. Frontend is still React + Vite + TS.
  The only frontend change is that `packages/contracts` is gone; TS
  types are now generated into `apps/web/src/api/types.gen.ts`.
- **D6** (dependency matrix) — the module names in the matrix table
  change from kebab-case to snake_case (`cost-accounting` ->
  `cost_accounting`). The allowed/forbidden edges themselves do not
  change.
- **D7** — rewritten.
- **D8** — rewritten.
- **D9** — module ownership of each rule is unchanged. File paths
  follow D8 conventions (`moisture_deduction.py` not
  `moisture-deduction.ts`).
- **D10** — the logger is `structlog` (Python) instead of `pino`
  (Node). Same required fields, same redaction rules, same audit-log
  separation. Read `apps/api/src/infra/telemetry/logger.ts` as
  `apps/api/src/packyoricebag/infra/telemetry/logger.py`.
- **D11** — unchanged.
- **D12** — rewritten.
- **D13** — the git workflow, commit message format, and AI-agent
  contract are unchanged. Test commands in examples (`pytest ...`
  instead of `pnpm test ...`) reflect Python.
- **D14** — unchanged.
- **D15** — rewritten.
- **FINAL-STATEMENT** — read `pnpm` in the repo-tooling bullets as
  `uv`; `apps/api/src/modules/` as
  `apps/api/src/packyoricebag/modules/`; `index.ts` as `__init__.py`.
  The 12 mandatory engineering standards and the R-01 / R-02 items are
  language-neutral and unchanged.

Postgres, domain architecture, inventory architecture, financial
architecture, transaction specification, security, deployment, and
module boundaries are all unchanged.
