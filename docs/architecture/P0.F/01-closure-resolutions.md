# P0.F Closure Resolutions (F-01..F-08)

## F-01 (P1) Correct repository tree
Finding: P0.2 D2 listed inventory/ twice (module list plus exemplar), risking a duplicate-directory
reading; docs/modules/ was speculative; e2e toolchain ownership was implicit.
Correction [R]:
- Each module directory appears exactly once. Exemplar internal layouts are documentation, not
  additional directories.
- Remove docs/modules/ from the canonical tree. Module charters live at
  backend/src/pyrb/modules/<module>/README.md (P0.2 D11).
- e2e/ uses Playwright from frontend devDependencies; no separate e2e package.json.
- docs/architecture/ contains P0.1, P0.2, P0.3, P0.4, P0.F.
- docs/adr/ is the PLANNED canonical ADR register (not yet created; founding ADRs in docs/architecture/P0.1/adr/); P0.1/adr/ remains the historical founding set.

Canonical TARGET tree (PLANNED, not actual repo state; exemplars not duplicated):
    pyrb/
    ├── README.md, CHANGELOG.md, .gitignore, .editorconfig
    ├── .github/workflows/            ci.yml, release.yml (specified, not created here)
    ├── backend/
    │   ├── pyproject.toml, requirements.lock, alembic.ini, .env.example, Dockerfile
    │   ├── alembic/{env.py, script.py.mako, versions/}
    │   ├── seeds/README.md
    │   ├── src/pyrb/
    │   │   ├── main.py, worker.py, config.py
    │   │   ├── platform/{ids,money,quantity,errors,pagination,clock}.py
    │   │   ├── platform/{db,audit,outbox,jobs,idempotency,numbering,settings}/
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
    │   │       └── reporting/      (read-only)
    │   └── tests/{unit,integration,concurrency,architecture,security,perf,fixtures,vectors}/
    ├── frontend/
    │   ├── package.json, package-lock.json, vite.config.ts, tsconfig.json, index.html, Dockerfile
    │   ├── public/, tests/setup.ts
    │   └── src/{main.tsx, app/, api/, auth/, components/, layouts/, features/, lib/, styles/}
    ├── contracts/{openapi.json, README.md}
    ├── e2e/{playwright.config.ts, specs/}
    ├── infra/compose/{docker-compose.yml, compose.cloud.yml, compose.onprem.yml, Caddyfile, .env.example}
    ├── infra/backup/README.md
    ├── scripts/                      dev/test/check/export-openapi/generate-client + doc generators
    └── docs/
        ├── adr/                      living register (ADR-016+); index links founding set
        ├── architecture/{P0.1,P0.2,P0.3,P0.4,P0.F}/
        ├── project/{STATUS.md, OPEN-ISSUES.md, HANDOFF.md}
        └── guides/{getting-started,development-termux,testing,deployment,backup-recovery,security}.md

Module internal profiles remain exactly as P0.2 D4 (full/lean/read-only). No module is duplicated.
Status: RESOLVED. Verified against P0.1 D4/D5, P0.2 D2/D3/D4/D11, P0.3 D3, P0.4 D4.

## F-03 (P1) Complete deployment lifecycle
Finding: deployment pieces existed (Compose, backups, CI gates) but no single end-to-end lifecycle.
Correction [R] — profile-independent lifecycle (host profile C/L remains ADR-013 Proposed):
1. Develop on branch; local check.sh subset; honest report of CI-only suites not run.
2. PR: full blocking gate (P0.4 D15). No production secrets in PR/fork runs.
3. Merge to main: full gate + E2E + artifacts.
4. Tag release candidate: release gate; build backend image/package + frontend static bundle;
   produce evidence bundle (test reports, marker union, migration validation, scans, build hashes).
5. Pre-deploy: owner approval; verified backup immediately before migration; migration hand-review;
   confirm expand-contract compatibility; confirm old/new app coexistence plan.
6. Deploy order: expand migrations -> app swap -> worker swap -> health/readiness checks ->
   smoke tests -> monitor. Worker and app run the same release version; jobs remain idempotent.
7. Contract migrations only after old version drained and no old readers/writers remain; backup
   checkpoint required; destructive change requires ADR.
8. Post-deploy verification: invariant checks (ledger/balance reconciliation, journal balance,
   control-account reconciliation), error-rate/latency watch, outbox/job backlog watch.
9. Rollback: app/worker image rollback with forward-compatible schema. Schema downgrade is NOT the
   default rollback. Restore from verified backup only for data corruption or irreversible migration
   failure; run invariant suite before reopening.
10. Record deployment + restore evidence in STATUS/HANDOFF; quarterly restore drill remains mandatory.
Status: RESOLVED (lifecycle defined). Host profile, RPO phase-2 WAL remain open.
Verified against P0.1 D13, P0.2 D2/D13, P0.3 D12/D15, P0.4 D14/D15.

## F-02 (P1) Clarify privilege-test semantics
Finding: P0.2 D6/D12 wording could imply DB grants enforce runtime module write boundaries.
Correction [R] (aligns with P0.3 D3/ADR-DB-014):
- pyrb_app runtime role is intentionally a member of all module roles because one transaction spans
  modules. DB grants alone do NOT enforce module write ownership at runtime.
- pyrb_mod_<module> NOLOGIN roles exist for grant-structure verification: tests SET ROLE to each
  module role and assert own-schema DML allowed, foreign-schema DML denied.
- pyrb_report is genuinely read-only (SELECT only; no DML).
- Runtime boundary enforcement is import-linter + AST architecture tests + facade contract tests.
- Rename intent in future test names: "schema grant structure tests", not "module boundary enforcement".
Status: RESOLVED. No Accepted ADR changed. Verified against P0.1 D5/D16, P0.2 D6/D12, P0.3 D3/DB-014,
P0.4 D6/D14/D15.

## F-04 (P2) Establish documentation authority
Correction [R] — single authority hierarchy:
1. Accepted ADRs (docs/adr/ living register; P0.1/adr historical founding set) are binding.
2. P0.F resolves ONLY F-01..F-08 and clarifies conflicts listed herein; it does not reopen architecture.
3. P0.1 = architecture authority; P0.2 = repository/standards authority; P0.3 = database authority;
   P0.4 = quality/CI authority. Each remains authoritative within its domain.
4. docs/project/STATUS.md is the only living state tracker; HANDOFF.md is a snapshot; OPEN-ISSUES.md
   references P0.1 R-xx / P0.3 DB-R-xx ids and never duplicates risk text.
5. Module charters live next to code. No document copies another's content; link instead.
6. Future change to an Accepted ADR requires a new superseding ADR; business-policy values remain [O]
   until validated by dated source.
Status: RESOLVED. Verified against P0.1 index, P0.2 D11/D14, P0.3 index, P0.4 D20.

## F-05 (P2) Confirm PostgreSQL major
Correction [Decision]: PostgreSQL 17 is the foundation pin for development, CI, and production.
PostgreSQL 16 is a fallback ONLY via an explicit superseding ADR if the chosen host cannot provide 17.
This is within P0.1 ADR-004 (16 or 17) and resolves P0.3 ADR-DB-001 pin (now Accepted via closure).
CI service containers, local Termux cluster, and production must all run major 17. Minor versions
patched promptly. Host profile (ADR-013) remains Proposed but MUST offer PG 17.
Status: RESOLVED. Verified against P0.1 ADR-004/D2, P0.2 D15, P0.3 D2/DB-001/D18, P0.4 D1/D14.

## F-07 (P2) Clarify credential boundaries
Correction [R]:
| Boundary | Rule |
|---|---|
| CI test environment | synthetic non-secret test config only; NO production credentials ever |
| PR/fork runs | no deploy secrets; no protected-environment access |
| deploy job | protected environment + manual approval; scoped deploy SSH key; least privilege |
| production runtime | secrets only on host/secret store; never in repo, images, logs, or artifacts |
| backup encryption | keys stored separately from backup artifacts; access-controlled |
| DB roles | distinct owner/app/report/module-verification roles; passwords rotated; never logged |
| agents | never request, store, or use production credentials; report if a task requires them |
| logs/artifacts | never-logged list enforced (P0.2 D10); CI logs scanned for secret patterns |
Status: RESOLVED. Verified against P0.1 D11, P0.2 D13, P0.3 D15, P0.4 D11/D14.

## F-08 (P2) Specify transactional numbering
Correction [R] (refines P0.1 D9/D10, P0.3 D4/DB-003):
- Official human document numbers are allocated ONLY at posting, inside the SAME transaction as the
  posting itself. Drafts never receive an official number.
- Allocation: advisory transaction lock keyed by series (org, branch, document type, fiscal series)
  -> update series row -> write document number -> commit. Rollback releases the number (no gap).
- Unique (series_id, number) and unique document number per org/branch/type/series prevent duplicates.
- Retry after commit-ambiguity returns the already-allocated number via idempotency record.
- PostgreSQL SEQUENCE is NOT used for official gapless-on-commit numbers (sequences do not roll back).
- Document numbers are never primary keys and never authorization credentials.
- Legal tax-invoice continuity rules remain [O R-05]; if law requires different semantics, new ADR.
Status: RESOLVED. Verified against P0.1 D9/D10, P0.2 D8, P0.3 D4/DB-003, P0.4 D6/D8.

## F-06 (P3) Define performance evidence requirements
Correction [R] — evidence required before claiming any NFR target met (targets remain [A]):
1. Host spec (CPU/RAM/storage), PG major 17 + non-default config, app/worker pool sizes.
2. Dataset scale and seed (P0.4 D13 synthetic mill; deterministic).
3. Workload mix, concurrency level, warmup duration, measured duration.
4. p50/p95/p99 latency per critical operation; throughput; 5xx error rate; domain-409 rate reported
   separately (expected conflicts are not server errors).
5. pg_stat_statements top queries; EXPLAIN (ANALYZE, BUFFERS) for critical paths; slow-query log.
6. Connection-pool saturation/wait time; process RSS; lock waits, deadlock/serialization counts.
7. Comparison against P0.1 D12 / P0.4 D12 provisional targets; pass/fail with explanation.
8. CI run id + archived artifacts retained for trend comparison; critical-path regression beyond
   agreed threshold blocks release candidate (P0.4 ADR-QA-007).
Status: RESOLVED (requirements defined; no performance claim made). Verified against P0.1 D12,
P0.2 D12, P0.3 D13, P0.4 D12/D15/ADR-QA-007.
