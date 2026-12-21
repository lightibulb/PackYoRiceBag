# D3. Directory Responsibility Guide

RT = runtime code; DEV = development infrastructure (never imported by runtime).

| Directory | Responsibility | Never here | Access | RT/DEV |
|---|---|---|---|---|
| backend/src/pyrb | deployable application | tests, seeds, scripts | itself | RT |
| platform | shared kernel per D7 | any rice-mill rule; module imports | all modules (pure parts: domain too) | RT |

**RT/DEV note:** deployment artifacts now present are `Dockerfile`,
`.dockerignore`, `docker-compose.yml`, `.env.example`, `deploy/Caddyfile`,
`backend/src/pyrb/worker.py`, and `docs/guides/deployment.md` (the architecture
target tree's `infra/compose/` path is not used). `frontend/`, `e2e/`, and a
deployed production runtime are still absent; ADR-013 remains Proposed and D11
live HTTPS verification remains OPEN (see PHASE2-DECISIONS.md).
| modules/<m> | one bounded context | foreign internals; cross-schema writes | own; foreigners via facade | RT |
| modules/<m>/domain | pure invariants, aggregates, VOs, events | SQLAlchemy, FastAPI, Session, ORM | own module | RT |
| modules/<m>/application | command handlers (txn owners), queries, ports, DTOs, jobs | route decorators; foreign-table access | own; facade re-exports | RT |
| modules/<m>/infrastructure | ORM models, repos, views | business decisions; FastAPI | own; alembic env (models) | RT |
| modules/<m>/api | HTTP edge | business formulas; bypassing application | main.py | RT |
| backend/alembic | single migration history | edits to merged revisions | CI/deploy | DEV |
| backend/seeds | reference templates (provisional) | production data; validated-policy claims | documented loader | DEV |
| backend/tests | all backend tests | runtime importing test code | pytest | DEV |
| frontend/src/api/generated | generated contract client | hand edits | features via hooks | RT |
| frontend/src/components | generic reusable UI | domain imports; business formulas | all features | RT |
| frontend/src/features/<f> | domain screens | authoritative money/stock/permission logic | own feature | RT |
| frontend/src/lib | pure display utilities | business policy; API calls | all | RT |
| contracts | single API contract source | hand-written divergent schemas | generators, CI | DEV |
| e2e | cross-stack smoke | unit-level logic | CI only (no Termux browsers) | DEV |
| infra | deployment/ops config | secrets; app code | deploy | DEV |
| scripts | dev/CI entrypoints | business logic | developer, CI | DEV |
| docs | authority + continuity | generated API duplication | humans, agents | DEV |
| .github/workflows | CI/CD | secret values | GitHub | DEV |

Enforcement: facade rule (import package root only, never submodules); composition exceptions
are main.py, worker.py, alembic/env.py only; platform never imports modules. All enforced by
architecture tests + import-linter (D6, D12), not discipline.
