# D2. Complete Repository Tree

> **P0.F.1 NOTE:** TARGET structure only; NOT current repo contents.
> P0.F F-01 corrected tree supersedes inconsistencies herein.
> See docs/architecture/P0.F1/05-repository-tree-reconciliation.md.

Monorepo. One backend deployable, one frontend SPA, one database, one migration history.
Module internals shown for inventory (full) and org (lean); others follow their profile (D4).
Create subdirectories only when the module is built. No speculative empty folders.

    pyrb/
    ├── README.md
    ├── CHANGELOG.md
    ├── .gitignore
    ├── .editorconfig
    ├── .github/workflows/
    │   ├── ci.yml
    │   └── release.yml
    ├── backend/
    │   ├── pyproject.toml
    │   ├── requirements.lock
    │   ├── alembic.ini
    │   ├── .env.example
    │   ├── Dockerfile
    │   ├── alembic/
    │   │   ├── env.py
    │   │   ├── script.py.mako
    │   │   └── versions/
    │   ├── seeds/
    │   │   └── README.md
    │   ├── src/pyrb/
    │   │   ├── __init__.py
    │   │   ├── main.py
    │   │   ├── worker.py
    │   │   ├── config.py
    │   │   ├── platform/
    │   │   │   ├── ids.py
    │   │   │   ├── money.py
    │   │   │   ├── quantity.py
    │   │   │   ├── errors.py
    │   │   │   ├── pagination.py
    │   │   │   ├── clock.py
    │   │   │   ├── db/
    │   │   │   ├── audit/
    │   │   │   ├── outbox/
    │   │   │   ├── jobs/
    │   │   │   ├── idempotency/
    │   │   │   ├── numbering/
    │   │   │   └── settings/
    │   │   └── modules/
    │   │       ├── iam/            (full)
    │   │       ├── org/            (lean)
    │   │       ├── mdm/            (lean)
    │   │       ├── procurement/    (full)
    │   │       ├── weighqc/        (full)
    │   │       ├── inventory/      (full)
    │   │       ├── production/     (full)
    │   │       ├── costing/        (full)
    │   │       ├── sales/          (full)
    │   │       ├── finance/        (full)
    │   │       ├── tax/            (full)
    │   │       ├── documents/      (lean)
    │   │       ├── workflow/       (lean)
    │   │       ├── reporting/      (read-only)
    │   │       ├── inventory/
    │   │       │   ├── __init__.py      facade __all__
    │   │       │   ├── README.md        module charter
    │   │       │   ├── domain/
    │   │       │   │   ├── aggregates.py
    │   │       │   │   ├── value_objects.py
    │   │       │   │   ├── rules.py
    │   │       │   │   ├── events.py
    │   │       │   │   └── errors.py
    │   │       │   ├── application/
    │   │       │   │   ├── commands/
    │   │       │   │   ├── queries/
    │   │       │   │   ├── ports.py
    │   │       │   │   ├── dto.py
    │   │       │   │   └── jobs.py
    │   │       │   ├── infrastructure/
    │   │       │   │   ├── models.py
    │   │       │   │   ├── repositories.py
    │   │       │   │   └── views.py
    │   │       │   └── api/
    │   │       │       ├── routes.py
    │   │       │       └── schemas.py
    │   │       └── org/
    │   │           ├── __init__.py
    │   │           ├── README.md
    │   │           ├── application/
    │   │           ├── infrastructure/
    │   │           └── api/
    │   └── tests/
    │       ├── conftest.py
    │       ├── unit/
    │       ├── integration/
    │       ├── concurrency/
    │       ├── architecture/
    │       └── fixtures/
    ├── frontend/
    │   ├── package.json
    │   ├── package-lock.json
    │   ├── vite.config.ts
    │   ├── tsconfig.json
    │   ├── index.html
    │   ├── Dockerfile
    │   ├── public/
    │   ├── tests/setup.ts
    │   └── src/
    │       ├── main.tsx
    │       ├── app/            router, providers, error-boundary
    │       ├── api/
    │       │   ├── generated/  committed; CI drift check
    │       │   ├── client.ts
    │       │   └── idempotency.ts
    │       ├── auth/
    │       ├── components/     generic UI only
    │       ├── layouts/
    │       ├── features/       created on first screen
    │       │   ├── procurement/
    │       │   │   ├── pages/
    │       │   │   ├── components/
    │       │   │   ├── forms/
    │       │   │   └── hooks/
    │       │   ├── inventory/
    │       │   └── finance/
    │       ├── lib/
    │       └── styles/
    ├── contracts/
    │   ├── openapi.json
    │   └── README.md
    ├── e2e/
    │   ├── playwright.config.ts
    │   └── specs/
    ├── infra/
    │   ├── compose/
    │   │   ├── docker-compose.yml
    │   │   ├── compose.cloud.yml     PROVISIONAL ADR-013
    │   │   ├── compose.onprem.yml    PROVISIONAL ADR-013
    │   │   ├── Caddyfile
    │   │   └── .env.example
    │   └── backup/README.md
    ├── scripts/
    │   ├── dev-termux-setup.sh
    │   ├── check.sh
    │   ├── test.sh
    │   ├── export-openapi.sh
    │   ├── generate-client.sh
    │   └── create_p01_spec.sh
    └── docs/
        ├── adr/                living register; index links founding set
        ├── architecture/
        │   ├── P0.1/
        │   └── P0.2/
        ├── project/
        │   ├── STATUS.md
        │   ├── OPEN-ISSUES.md
        │   └── HANDOFF.md
        └── guides/
            ├── getting-started.md
            ├── development-termux.md
            ├── testing.md
            ├── deployment.md
            ├── backup-recovery.md
            └── security.md

Tree rules: src layout prevents accidental imports; no top-level shared backend package
(platform kernel IS shared code, allowlisted D7); no common/utils/helpers grab-bags;
frontend features created on demand; module charters live next to code, not duplicated.
