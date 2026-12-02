# D2 — Complete Repository Tree (Python revision)

The tree is the target layout for P0.3 onward. Directories marked
`(P0.3+)` are created when the corresponding phase begins.

~~~text
packyoricebag/
├── .github/
│   └── workflows/
│       ├── ci.yml
│       ├── e2e.yml
│       └── deploy.yml
├── .vscode/
│   ├── settings.json
│   └── extensions.json
├── apps/
│   ├── api/                              # Python backend
│   │   ├── src/packyoricebag/
│   │   │   ├── api/                      # FastAPI app assembly
│   │   │   │   ├── main.py               # create_app()
│   │   │   │   ├── middleware/
│   │   │   │   ├── errors.py             # exception -> HTTP mapping
│   │   │   │   └── lifespan.py           # startup/shutdown
│   │   │   ├── worker.py                 # worker entrypoint (outbox + procrastinate)
│   │   │   ├── modules/
│   │   │   │   ├── iam/
│   │   │   │   ├── org_admin/
│   │   │   │   ├── master_data/
│   │   │   │   ├── procurement/
│   │   │   │   ├── weighbridge_qc/
│   │   │   │   ├── inventory/
│   │   │   │   ├── production/
│   │   │   │   ├── cost_accounting/
│   │   │   │   ├── sales/
│   │   │   │   ├── finance/
│   │   │   │   ├── tax_compliance/
│   │   │   │   ├── reporting/
│   │   │   │   ├── documents/
│   │   │   │   └── notifications/
│   │   │   ├── composition/              # wiring (only place cross-module imports concrete impls)
│   │   │   │   ├── container.py
│   │   │   │   ├── routes.py
│   │   │   │   └── event_handlers.py
│   │   │   ├── shared/                   # backend-internal shared kernel (D7)
│   │   │   │   ├── db/
│   │   │   │   ├── kernel/
│   │   │   │   ├── errors/
│   │   │   │   ├── logging/
│   │   │   │   ├── outbox/
│   │   │   │   ├── pagination/
│   │   │   │   ├── ids/
│   │   │   │   ├── time/
│   │   │   │   └── testing/
│   │   │   └── infra/                    # adapters to external systems
│   │   │       ├── blob_store/
│   │   │       ├── mailer/
│   │   │       ├── pdf/
│   │   │       ├── procrastinate_app.py
│   │   │       └── telemetry/
│   │   ├── tests/
│   │   │   ├── unit/
│   │   │   ├── integration/
│   │   │   ├── e2e/
│   │   │   ├── concurrency/
│   │   │   ├── architecture/             # import-linter contracts as pytest tests
│   │   │   └── conftest.py
│   │   ├── alembic/
│   │   │   ├── versions/                 # migration files
│   │   │   ├── env.py
│   │   │   └── script.py.mako
│   │   ├── alembic.ini
│   │   ├── pyproject.toml
│   │   ├── Dockerfile
│   │   ├── .python-version               # pins 3.12
│   │   ├── mypy.ini
│   │   ├── ruff.toml
│   │   ├── pytest.ini
│   │   └── importlinter.ini
│   └── web/                              # React frontend
│       ├── src/
│       │   ├── app/
│       │   ├── routes/
│       │   ├── features/
│       │   ├── components/
│       │   ├── lib/
│       │   ├── api/
│       │   │   ├── openapi.json          # generated, committed
│       │   │   ├── types.gen.ts          # generated, committed
│       │   │   └── client.ts             # hand-written fetch wrapper
│       │   ├── styles/
│       │   ├── main.tsx
│       │   └── vite-env.d.ts
│       ├── tests/
│       │   └── e2e/
│       ├── Dockerfile
│       ├── index.html
│       ├── package.json
│       ├── postcss.config.js
│       ├── tailwind.config.ts
│       ├── tsconfig.json
│       └── vite.config.ts
├── packages/
│   └── pyorice-common/                   # shared Python value types
│       ├── src/pyorice_common/
│       │   ├── money.py
│       │   ├── qty.py
│       │   ├── percent.py
│       │   ├── rate.py
│       │   ├── currency.py
│       │   ├── uom.py
│       │   ├── result.py
│       │   ├── errors.py
│       │   ├── ids.py
│       │   └── pagination.py
│       ├── tests/
│       ├── pyproject.toml
│       └── mypy.ini
├── db/
│   ├── seeds/
│   │   ├── default_chart_of_accounts.py
│   │   ├── default_uoms.py
│   │   └── demo/
│   │       └── demo_mill.py
│   └── fixtures/
│       ├── paddy_samples.json
│       └── qc_parameters.json
├── docs/
│   ├── P0.1/
│   ├── P0.2/
│   ├── adr/
│   ├── modules/
│   ├── runbooks/
│   ├── PROJECT_STATUS.md
│   ├── OPEN_ISSUES.md
│   ├── NEXT_TASK.md
│   ├── DECISIONS_INDEX.md
│   ├── ARCHITECTURE.md
│   ├── CONTRIBUTING.md
│   ├── API.md
│   └── CHANGELOG.md
├── infra/
│   ├── compose/
│   │   ├── docker-compose.yml
│   │   ├── docker-compose.dev.yml
│   │   └── docker-compose.staging.yml
│   └── caddy/
│       └── Caddyfile
├── scripts/
│   ├── dev.sh
│   ├── migrate.sh                        # one-shot: alembic upgrade head
│   ├── seed.sh
│   ├── generate_openapi.sh               # backend -> apps/web/src/api/
│   ├── backup.sh
│   ├── restore.sh
│   └── new_module.sh
├── .editorconfig
├── .env.example
├── .gitignore
├── .python-version                       # pins Python 3.12
├── .nvmrc                                # pins Node 22 (frontend)
├── Makefile                              # unified dev/test/lint targets
├── pyproject.toml                        # uv workspace root
├── uv.lock
├── pnpm-lock.yaml
├── pnpm-workspace.yaml
├── package.json                          # frontend scripts only
├── README.md
└── tsconfig.base.json
~~~

## Rules implied by this tree

1. Runtime code lives only under `apps/` and `packages/`. `db/`, `docs/`,
   `infra/`, `scripts/`, `.github/` are development or operations artifacts.
2. `apps/api/src/packyoricebag/modules/<ctx>/` is the only place a bounded
   context lives.
3. `packages/pyorice-common` is the only shared Python package. No new
   shared package without an ADR.
4. Alembic migrations live in `apps/api/alembic/versions/`. Modules do not
   ship their own migration folders.
5. `apps/web/src/api/openapi.json` and `types.gen.ts` are generated and
   committed. Do not hand-edit them. Regenerate via `make generate-openapi`.
6. `docs/P0.1/` and `docs/P0.2/` are frozen on sign-off. Pivot notes are
   allowed as additive files (this one exists).
