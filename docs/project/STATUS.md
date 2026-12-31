# Project Status

## Current snapshot (2026-12-30)

- **Current phase:** Phase 2 code-complete with operational gates open; **Phase 3
  procurement/inventory implemented (D12 B1–B5 branch schema/config complete;
  procurement/inventory branch grant provisioning deferred and owner acceptance
  pending); P3.1 procurement contracts/purchase orders
  implemented and CI-green, independent review pending; P3.2 gate entry and
  weighbridge operations implemented (migration 0037) and CI-green on real
  PostgreSQL, independent review pending; P3.3 quality inspection and
  procurement deductions implemented (migrations 0038-0040, verification
  remediated) and CI-green on real PostgreSQL, independent review pending;
  P3.4 paddy receiving and purchase receipts implemented and verification
  remediated (migrations 0041-0043: inventory receiving subset + purchase
  receipts, gate-level receipt uniqueness, destination/branch and owner/custody
  DB guards) and CI-green on real PostgreSQL, independent review pending;
  P3.5 procurement reconciliation and settlement preparation implemented and
  verification and final-audit remediated (migrations 0044-0052) and CI-green on
  real PostgreSQL, independent review pending; D11 deployment artifacts complete
  and live HTTPS ingress verification VERIFIED (2026-12-30) against the
  deployed Render frontend.**
- **Migration head:** **0052**
  (`0052_procurement_backfill_discrepancy_value_kind.py`; 0044 adds P3.5
  reconciliation/settlement preparation, 0045 splits live/approved scope
  uniqueness, 0046 enforces upstream-correction discrepancy resolution, 0047
  adds cross-table consistency guards and discrepancy value typing, 0048 removes
  the unsupported currency-mismatch discrepancy category, 0049 adds P3.2
  weighbridge immutability triggers, 0050 closes P3.5 approval/discrepancy DB
  guard gaps, 0051 adds branch-scoped composite FKs/line guards, 0052 backfills
  discrepancy value_kind for pre-0047 numeric rows).
- **Permission registry:** **135** capabilities: 128 organization-scoped, 7
  platform-scoped. Migration 0037 seeds 12 P3.2 procurement capabilities,
  migration 0038 seeds 12 P3.3 quality capabilities, migration 0041 seeds 6
  P3.4 purchase-receipt capabilities, and migration 0044 seeds 10 P3.5
  reconciliation/settlement capabilities (135 total).
- **Latest full-suite CI evidence:** run `52703706017` on code commit `c9c37ee`
  — success on Python 3.12.16 and 3.14.11 / PostgreSQL 17 and the frontend job
  (Render provisioning remediation + Operations contract tests): 647
  unit/architecture, 592 integration/db, 111 concurrency, 8 legacy-upgrade,
  marker-union gate 1345/1345 executed, 0 skipped/xfailed; frontend typecheck
  and Vite production build passed; format, lint, mypy, import-linter, bandit,
  dependency audit, repeated least-privilege role provisioning, least-privilege
  role probe, fresh/mid-revision/populated migrations, schema parity, OpenAPI
  export, Compose config validation, Dockerfile build, and Caddy validation all
  passed. Prior final-audit code run `52686406564` on `f20dd88`: 638/584/111/8,
  marker-union 1328/1328; earlier green runs `52126102930` on `7d09746`,
  `52109355202` on `6d34a26`, and `51382650400` on `82ddbe6`. These runs are
  CI-authoritative; DB tests remain not runnable in this Termux environment.
- **Deployment status:** **deployment artifacts complete; D11 live ingress
  verification VERIFIED (2026-12-30) — Render services live on `c9c37ee`.**
  Repository has `Dockerfile`, `.dockerignore`, `docker-compose.yml`,
  `.env.example`, `deploy/Caddyfile`, `deploy/Caddyfile.example`, minimal
  `backend/src/pyrb/worker.py`, `docs/guides/deployment.md`, plus the
  **additional Render Blueprint target** (`render.yaml`,
  `deploy/render/Caddyfile`, `scripts/render_entrypoint.py`). The earlier Render
  API pre-deploy failure (`SQLSTATE 42501`) was traced via Render PostgreSQL
  logs to the existing-role `ALTER ROLE` path attempting superuser-only
  attribute changes; the idempotent managed-Postgres fix, safe diagnostics,
  and least-privilege regression tests are committed in `401adf8`, and
  frontend/API Operations contract and authorization tests in `c9c37ee`.
  Render `pyrb-api`/`pyrb-web`/`pyrb-worker` are live on `c9c37ee`; API
  pre-deploy logged `provisioned least-privilege roles: pyrb_app, pyrb_report`.
  Live verification on 2026-12-30: `/healthz` 200, `/readyz` 200
  (`database: ok`), unauthenticated `/api/v1/operations/status` through the
  frontend proxy returns 401, and
  `python scripts/verify_ingress_limit.py --base-url https://pyrb-web.onrender.com`
  exited 0 with `http_status=413 host=pyrb-web.onrender.com loopback=False` /
  `INGRESS_VERIFIED`. Authorized browser-level `/operations` smoke and
  production heartbeat recording remain operator actions; CI role/grant,
  Compose config, Dockerfile build, Caddy validation, and artifact tests prove
  repository configuration and live probe evidence is recorded in
  `REMEDIATION.md`.
- **Phase 3 entry gate:** branch-level authorization **OPEN — B1–B5 branch schema/
  config completed, but ADR-029 remains Proposed and procurement/inventory
  branch-scoped grant provisioning is deferred (ADR-029 B3). Owner direction
  recorded 2026-12-30: single-branch deployment posture with organization-scoped
  permissions; multi-branch expansion requires branch grants. The Operations
  console warns when multiple active branches exist.**
- **Operational assurance (2026-12-30/31):** backend `GET /api/v1/operations/status`
  and operator console `/operations` surface retention/backup/restore/D11
  heartbeat freshness and branch posture; `scripts/record_ops_heartbeat.py`
  writes append-only service heartbeats; systemd timer/service templates and
  backup/retention/ingress scripts are in `deploy/systemd/`. Free hosted
  retention automation is now in the repository (`263ad18`): GitHub Actions
  `.github/workflows/retention.yml` + `scripts/run_scheduled_retention.py`
  record retention success/failed through authenticated
  `POST /api/v1/operations/heartbeat` (retention-only capability) without a paid
  Render Cron Job; it still needs GitHub secrets and one real scheduled run.
  Single-branch posture is enforced in branch create/activate commands
  (`0cff68b`, `org.single_branch_posture`) while multi-branch remains blocked
  on ADR-029. Free local restore-drill and monitoring runbooks were added
  (`docs/guides/backup-recovery.md`, `docs/guides/deployment.md`). Runtime image
  uses runtime-only `backend/requirements.prod.lock`; reporting role
  PII/raw-import grants and implicit future-table grants were removed. D11 live
  ingress verification passed on 2026-12-30; backup drill, configured
  monitoring/alert delivery, first scheduled retention heartbeat, and
  authenticated `/operations` browser smoke remain operator actions.

Everything below this snapshot is a dated chronological record. Earlier entries
describing migration head `0029` / 77 capabilities or claiming the deployment
stack exists are archived snapshots, not current state.

## Archived snapshot — P2.5 authored (2026-12-14; superseded by current snapshot)

The following block is preserved as history. It describes the repository at
head 0029 with 77 registered capabilities; later migrations 0030–0032 and the
retention/auth hardening changed those values.

### Migration chain
Single linear history, head **0029** (mdm import governance). CI exercises fresh
upgrade, downgrade-to-base, re-upgrade, mid-revision (0010) upgrade, AND the
populated-legacy upgrade (`legacy_upgrade`).

### Permission registry
77 registered capabilities: 70 organization-scoped, 7 platform-scoped.
Migration 0029 seeds 6 codes as frozen literals; grants NOTHING to roles.

### Executed verification evidence
- P2.1 / P2.2 / P2.3 / P2.4 CI: **GREEN, owner-reported** (run ids not captured in
  the snapshot; record them — P25-12).
- P2.5 CI runs (3.12 and 3.14 / PG17): `PENDING`.
- P2.5 on-device gates: recorded by the apply script output at apply time;
  anything not printed as PASSED there is NOT verified.

### P2.5 delivered (authored)
- ImportJob / ImportRow with a DB-enforced state machine; preview is a database
  precondition of approval and execution.
- CSV-only pipeline delegating every write to existing P2.1-P2.3 handlers.
- Create-only, preview-gated, per-row transactions; idempotency from existing
  unique constraints; session advisory lock for concurrent execution.
- Read-only governance scan; permission-controlled CSV export with formula
  neutralization; registry-generated templates.
- 11 endpoints; P1.2 auth at edge AND command; ADR-028 active-org writes;
  P1.4 same-transaction audit.

### Open blockers before P2.5 acceptance AND Phase 2 closure
- Full CI evidence for head 0029 on 3.12 AND 3.14 / PG17.
- Owner ratification: P25-01 (scope deferral), P25-02 (transaction semantics),
  P25-03 (advisory-lock deviation), P25-04 (proxy body limit).
- P2.1-P2.4 CI run ids must be recorded (P25-12).
- Existing deployments: provisioning + bootstrap (P25-11).

### Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless installed; CI is
authoritative. argon2 absence locally produces a documented 4-error mypy cascade
in iam/application/auth_service.py. Run mypy from inside `backend/`.

Next task: owner — run the P2.5 apply script, push, record CI run ids, ratify
P25-xx, then assess Phase 2 closure. Do NOT begin Phase 3 before that. (Archived:
these P2.5 snapshot statements were written before the later remediation runs
recorded below.)

## P2.5 local gate run (operator, 2026-12-14)
Fast subset: **442 passed, 2 failed** — unapproved HTTP 413 (P25-13) and a wrong
CSV expectation (P25-14); ruff also reported F821 func (P25-15). The follow-up
script then aborted on its own prose-matching scan (P25-22) before any gate ran.
All fixed, plus re-audit findings P25-16..21 and pre-empted mypy issues P25-26.
Re-run result: PENDING. PostgreSQL integration, concurrency and the full CI
matrix for head 0029 remain NOT RUN.

## P2.5 mypy run (operator, 2026-12-14)
`python -m mypy` checked 177 source files and reported **2 errors**, both real
production typing defects in P2.5 (P25-27 reused `_warnings` across two return
types; P25-28 rebound a non-optional `job` to an optional in the broad except
handler). Fixed with AST-scoped edits. Re-run result: PENDING (record it here).
PostgreSQL integration and concurrency for head 0029 remain NOT RUN.

## P2.5 integration run (operator, 2026-12-14)
Reported **279 passed, 8 failed**. Single root cause: the delegated handlers
re-check the target entity's create capability, and (a) preview did not check it
(P25-31, production gap) while (b) two test contexts omitted uom_permissions
(P25-32, 8 failures). Fixed: preview and execution now enforce the same
requirement; contexts corrected; a privilege-escalation regression added.
Re-run result: PENDING. Concurrency for head 0029 and the full CI matrix remain
to be confirmed.

## P2.5 FK-proof run (operator, 2026-12-14)
Reported **288 passed, 1 failed**. The 8 earlier capability failures cleared and
the privilege-escalation regression passes. The remaining failure was a TEST
defect (P25-34): the composite-FK proof collided with uq_import_row_job_number
before the FK could fire. Fixed by using an unused row number. Re-run result:
PENDING. P2.5 concurrency and the full CI matrix for head 0029 remain to be
confirmed.

## Phase 2 remediation run (authored, NOT EXECUTED)
Implemented: F1 advisory-lock ownership (pinned connection), F2 preview/execution
validation parity, F3 active-reference resolution, F4 approval audit, F6 body-limit
middleware + ingress template, F7 duplicate natural keys, F8 formula hardening.
Deferred with rationale: F5 retention window (owner decision), F9 ImportRow state
migration (needs data reconciliation), F10 storage effective usability (API
contract decision).

Evidence status: the authoring agent had no shell, PostgreSQL, Git or GitHub
access. NO baseline run, NO test execution, NO CI verification was performed here.
Historical baseline 3bbe7a2e / run 49214046001 is OWNER-REPORTED and was not
re-verified. Phase 2 remains NOT READY FOR CLOSURE until the full suite and CI
pass on the remediation commit and the deferrals are resolved.

## P2R ASCII/harness run (operator, 2026-12-15)
Observed: unit + architecture **477 passed**. ruff failed on intentional
full-width glyphs (P2R-11); the mypy harness silently skipped mypy because /tmp
does not exist on Termux (P2R-12, false-green). Both fixed. Re-run result:
PENDING. mypy and DB gates remain to be confirmed on the remediation commit.

## P2R typing run (operator, 2026-12-15)
First genuine mypy run on the remediation batch: 14 errors — 5 lambda-inference
(P2R-13), 5 Select-arity (P2R-14), and the 4 documented argon2-absence errors.
Both production typing defects fixed. Re-run result: PENDING. DB/concurrency and
CI for the remediation commit remain NOT VERIFIED.

## Phase 2 remediation evidence (owner-reported, 2026-12-15T07:56:37Z)
- Commit SHA: `f2193088ada6fb13a8bdb404f8bfdced57ffbfb7`
- GitHub Actions run: `49478706733` — **GREEN, owner-reported**
- Matrix: Python 3.12 and 3.14 / PostgreSQL 17 (owner-reported)
- Migration head: **0029** (the remediation added NO migration)
- Permission registry: **77** capabilities (unchanged by the remediation)
- Audit catalogue: `mdm.import.approved` added (F4)

The authoring agent had no shell, PostgreSQL, Git or GitHub access and executed
nothing itself. Every green claim above rests on the operator's run 49478706733.
Earlier PENDING entries in this file are HISTORY and are superseded by this entry
for commit `f2193088ada6fb13a8bdb404f8bfdced57ffbfb7` only.

### Still OPEN at this commit (green CI does not close these)
- F5 payload retention — High — NOT IMPLEMENTED (owner retention window required)
- F6 ingress body limit — High — PARTIAL (template only; deployment unverified)
- F9 ImportRow state machine — Medium — DEFERRED (needs migration 0030 + census)
- F10 storage effective usability — Medium — DEFERRED (Option A/B decision)

### Phase 2 verdict at this commit
**NOT READY FOR CLOSURE.** Two High-severity findings remain open. It becomes
CONDITIONALLY READY once F5 and F6 are resolved or formally risk-accepted, and
READY once the deferrals are ratified.

### Phase 3 gate
ADR-025: branch-level authorization is NOT implemented. Organization-level
authorization is NOT branch-level security. This is a hard Phase 3 security gate.

## P2R-F5 minimisation run (authored, execution pending)
Terminal-row raw payloads (created / already_exists / blocked) are now cleared.
Retryable-row purging exists but requires an OPERATOR-SUPPLIED window; no default
is invented. F5 therefore moves from NOT IMPLEMENTED to PARTIAL: the remaining
item is the owner's retention window plus scheduling.
F9 remains deferred; scripts/import_row_state_census.py is the read-only
prerequisite. F10 remains deferred (recommended: Option B, additive
effective_status). F6 ingress still requires deployment.
The authoring agent executed nothing; CI on the resulting commit is authoritative.

## P2R-F10 run (authored, execution pending)
Storage-location effective usability implemented as Option B (additive derived
effective_status; no status mutation; P1.3 warehouse semantics unchanged).
F10 moves from DEFERRED to IMPLEMENTED pending test evidence.
Remaining Phase 2 items: F5 retention window (owner value + scheduling),
F9 migration 0030 (needs census output + authorisation), F6 ingress deployment.
scripts/local_gates.sh is now the single local harness; it matches CI's perimeter.
The authoring agent executed nothing; CI on the resulting commit is authoritative.

## P2R-F9 run (authored, execution pending)
Migration head advances to **0030** (ImportRow transition enforcement). No
permission seed; registry stays at 77. Schema parity unaffected (no constraint or
index name changes). F9 moves from DEFERRED to IMPLEMENTED pending test evidence.
Remaining Phase 2 items: F5 retention window (owner value + scheduling) and F6
ingress deployment. The authoring agent executed nothing; CI on the resulting
commit is authoritative.

## P2R-23 checker run (operator, 2026-12-15)
Migration 0030 unchanged. The shape scan's fourth prose-scanning defect was fixed
by extracting SQL bodies by assignment target name, now permanent as
scripts/assert_migration_shape.py with a non-vacuity self-test.
Head remains **0030**; permission registry 77; no schema-name changes.
DB / concurrency / legacy_upgrade / full matrix remain CI-authoritative.

## P2R-24 regression suites (authored, execution pending)
The mandated regression tests for F3 (inactive/cross-org references), F4 (approval
audit atomicity and attribution) and F7 (duplicate natural keys) were missing and
are now authored, together with an F2 preview/approval/execution agreement test.
Head remains **0030**; no production or migration change in this batch.
These suites have NOT been executed here; CI is authoritative.

## P2R-25 completion run (authored, execution pending)
F5 mechanism complete: terminal clearing, retryable-row expiry (pending -> failed,
legal per 0030) and abandoned-job purging. 'approved'/'processing' stay excluded.
Operational tooling shipped: purge CLI and ingress-verification probe.
Consolidated docs/project/PHASE2-DECISIONS.md and PHASE2-CLOSURE.md added.
Head remains **0030**; permission registry 77; no migration in this batch.
Verdict: NOT READY pending CI on 0030, the retention window/schedule, and ingress
deployment. The authoring agent executed nothing.

## P2R-27 payload run (operator, 2026-12-15)
Integration reported **352 passed, 9 failed**: 6 ambiguous-parameter test-SQL
errors (P2R-28) and 3 REAL payload-clearing defects (P2R-27, autoflush=False plus
stale identity map under expire_on_commit=False). Both fixed. Re-run: PENDING.
Head remains **0030**; no migration change; no assertion weakened.

## CI evidence 49735655554 (FULL, verified by scripts/verify_ci_evidence.py)
- Commit SHA: `249eb17f762648a88e56a5ffa4be2e06c19bab31` — matched the local HEAD at verification time.
- Conclusion: `success` / status `completed`.
- Run URL: https://github.com/lightibulb/PackYoRiceBag/actions/runs/49735655554
- JUnit artifacts parsed: True
- Marker-union gate observed in log: True
- Missing required suites: none
- Every required suite was found in the run's JUnit artifacts: test_import_lock_ownership, test_import_payload_retention, test_import_payload_expiry, test_import_row_state_machine, test_import_approval_audit, test_import_reference_and_parity, test_import_duplicate_keys, test_import_body_limit, test_location_effective_status, test_import_concurrency, test_location_concurrency.

This entry was written only after the verifier confirmed the run belongs to the recorded commit. It supersedes earlier PENDING entries for commit `249eb17f762648a88e56a5ffa4be2e06c19bab31` only.

## P2RES residual remediation (authored; CI pending)
Migration head advances to **0031** (retention capability + ImportRow entity_id
immutability). Permission registry 77 -> **78**.

Corrected in this batch:
- 'uploaded' and 'preview_ready' jobs are no longer purged; their payloads are
  still required by preview/approve/execute.
- Purge locks each parent ImportJob FOR UPDATE in the same order as the
  lifecycle handlers and re-checks eligibility under that lock.
- Approve and execute REFUSE any job with expired rows, so a job can never
  become executable after its payload was irreversibly removed.
- Retention requires the dedicated mdm:imports.retention.manage capability at
  BOTH the route and the application handler.
- The retention CLI captures the real Set-Cookie via CookieJar and refuses
  redirects.
- Preview parity extended to identical conversion units, category self-parent
  and product-unit dimension compatibility.
- Purge reports jobs examined/skipped/affected and rows purged.

Local gates observed: ruff clean, mypy argon2-cascade only, unit+architecture
green. DB / concurrency / legacy_upgrade / full matrix remain CI-authoritative.
The authoring agent executed nothing against PostgreSQL.

## Owner decisions D10/D11/D12 (2026-12-16)
Migration head: **0031**. Permission registry: **78**. No code change in this
batch; documentation and gate lists only.

- **D10 POLICY APPROVED / IMPLEMENTATION DEFERRED.** A 90-day abandonment window
  is owner-approved as business policy, deferred to Phase 3. Phase 2 retains
  `uploaded` and `preview_ready` payloads INDEFINITELY. No `expired` job status
  exists and no abandonment deletion is performed. Verified against
  PURGEABLE_JOB_STATUSES and the ImportJob status vocabulary.
- **D11 OPEN — deployment verification.** Production ingress protection is
  unverified until the example configuration is actually deployed and
  scripts/verify_ingress_limit.py passes against the deployed ingress.
  Middleware tests do not satisfy this.
- **D12 OPEN — hard Phase 3 gate.** ADR-025 branch-level authorization remains
  unimplemented. docs/project/PHASE3-GATES.md records the seven required areas of
  the approved architecture that must exist before Phase 3 begins.

All other adopted decisions (D1-D9) remain authoritative and unchanged.
Phase 3 entry requirements are recorded in docs/project/PHASE3-GATES.md.

## Least-privilege role provisioning hardening (2026-12-19)
Migration head: **0032**. Permission registry: **78**.

- `scripts/provision_ci_roles.py` no longer embeds passwords. It requires
  non-default `PYRB_APP_PASSWORD` and `PYRB_REPORT_PASSWORD` environment secrets
  (minimum 16 chars, distinct) and validates `rolsuper`, `rolcreaterole`,
  `rolcreatedb`, `rolbypassrls`, `rolinherit`, and `rolcanlogin` after hardening
  both roles and masks generated secrets in CI output.
- Schema-wide table grants were replaced by explicit per-table runtime
  privileges (`audit.event` SELECT/INSERT only; permission catalogue SELECT only;
  DELETE only on `iam.role_permission` and `config.setting_value`) plus
  `ALTER DEFAULT PRIVILEGES` for future module tables.
- `pyrb_report` no longer has `SELECT` on all tables. Sensitive `iam` and
  `audit.event` access is column-scoped, excluding `iam.user.password_hash`,
  `iam.user.login_identity`, `iam.session.id`, `iam.session.token_hash`,
  `iam.session.csrf_token_hash`, session client metadata, and audit
  `metadata`/`client_ip`/request-correlation fields.
- CI generates ephemeral role passwords per run instead of using committed
  defaults. Added unit coverage for secret validation/privilege maps and a
  DB-marked integration test proving `pyrb_report` cannot read excluded columns.
- Local checks executed: compileall, ruff check/format, 90 architecture/unit
  tests, metadata/privilege-map validation, and workflow YAML/Python syntax
  verification; PostgreSQL DB/privilege tests remain CI-authoritative (not
  runnable locally without PostgreSQL/argon2/psycopg).

## Session token hardening (2026-12-19)
Migration head: **0032**. Permission registry: **78**.

- Session cookies carry a random high-entropy bearer token; only its SHA-256
  digest is stored in `iam.session.token_hash`. `iam.session.id` is an internal
  non-credential correlation ID used in audit `resource_id`.
- The login response no longer returns `session_id`; session lookup, CSRF
  validation, logout, and revocation resolve the cookie token by hash.
- Migration `0032` revokes all pre-existing sessions and assigns unique random
  token hashes so legacy raw-ID cookies and previously exposed audit values stop
  working. Downgrade drops the column and constraint.
- Local checks executed: static/unit/architecture and focused logic simulations
  only; DB, concurrency, and legacy-upgrade suites remain CI-authoritative.

## CI evidence 49796098049 (FULL, verified by scripts/verify_ci_evidence.py)
- Commit SHA: `ee40077e68eda866f188dbc0375e04ed3e0b48d7` — matched local HEAD at verification time.
- Conclusion: `success` / status `completed`.
- Run URL: https://github.com/lightibulb/PackYoRiceBag/actions/runs/49796098049
- JUnit artifacts parsed: True
- Marker-union gate observed: True
- Missing required suites: none

Recorded only after the verifier confirmed the run belongs to this commit.
Supersedes earlier PENDING entries for `ee40077e68eda866f188dbc0375e04ed3e0b48d7` only.

## Request-body-limit and correlation hardening (2026-12-19)
Migration head: **0032**. Permission registry: **78**.

- Request-body limiting now applies to every HTTP method, including
  `DELETE /api/v1/config/values` whose parsed JSON body was previously
  unbounded by application middleware. Content-Length and chunked bodies are
  capped at 1 MiB and bounded bodies are replayed unchanged to the route.
- Rejections return HTTP **413** with the RFC 9457 problem code
  `platform.request_body_too_large`; the approved error-taxonomy status set now
  includes 413. `ImportFileTooLargeError` remains 422.
- `RequestBodyLimitMiddleware` is registered inside `RequestContextMiddleware`
  so rejections carry the correlation ID, echo `X-Request-ID`, set `instance`
  to the correlation ID, and emit an `http.request` access log. The access log
  is now emitted before resetting the correlation context so its
  `correlation_id` is populated.
- `scripts/verify_ingress_limit.py` still treats only a non-loopback HTTPS 413
  without the application problem code as ingress evidence; an application-only
  413 (or legacy 422) exits 2. Deployment docs updated accordingly.
- Local checks executed: compileall, ruff check/format, and
  `495 passed` across architecture/unit tests including new middleware and
  ingress-classification regressions. DB-marked integration tests (including
  the updated body-limit suite) remain CI-authoritative because PostgreSQL,
  `argon2`, and `psycopg` are unavailable locally.

## Authentication hardening (Finding 6, 2026-12-19)
Migration head: **0032**. Permission registry: **78**.

- Centralized IAM credential policy (`application/password_policy.py`):
  login identities must be 3-255 characters and non-blank; passwords must be
  8-256 characters, non-blank, not a single repeated character, and not in the
  common-password denylist. Enforced by IAM user creation, organization
  provisioning (via the IAM facade), and all public bootstrap functions.
  `LoginRequest` and provisioning/user-create schemas carry explicit bounds;
  login only bounds password length so legacy credentials and lockout timing
  remain verifiable.
- Successful active/unlocked logins check `PasswordHasher.check_needs_rehash`;
  outdated Argon2 hashes are upgraded and persisted in the login transaction.
  The replacement is computed outside the user row lock and applied under
  `FOR UPDATE` only when the locked stored hash still matches the verified
  candidate, preventing stale overwrite of a concurrent rehash.
- `/api/v1/auth/login`, `/api/v1/auth/session`, and `/api/v1/auth/logout`
  return `Cache-Control: no-store` and `Pragma: no-cache`.
- `platform/log.py` scrubs quoted JSON key/value forms, the entire
  `Authorization` value including `Bearer <token>`, recursive structured
  values, allowlisted log extras, and correlation IDs before JSON emission.
- Residual risks recorded in `docs/project/OPEN-ISSUES.md` (P11C-10 global
  per-user lockout DoS, P11C-11 per-worker rate limiting/proxy IP forwarding,
  P11C-12 read-only idle-expiry policy).
- Local checks executed: compileall, ruff, and architecture/unit suites.
  DB-marked integration/concurrency tests (including rehash and HTTP
  no-store regressions) remain CI-authoritative because PostgreSQL, `argon2`,
  and `psycopg` are unavailable locally.

## Branch-level authorization schema and context (D12 B2, 2026-12-20)
Migration head: **0033**. Permission registry: **80**.

- Adds `iam.user_branch_assignment` (explicit user-to-branch assignment with
  composite FK to the branch's organization, partial unique index on active
  assignments) and a nullable `iam.grant.branch_id` with composite FK to
  `org.branch` and a partial unique index for active branch-scoped grants.
- Existing grants keep `branch_id = NULL` and remain organization-scoped; no
  data is modified and no organization authority is widened into branches.
- Seeds `iam:branches.assign` and `iam:branches.revoke` (organization-scoped).
- Adds `BranchContext`, `resolve_branch_permissions` (matches only grants whose
  `branch_id` equals the verified branch; org-scoped grants never contribute),
  `authorize_branch`, and `require_branch_permission`.
- Local checks executed: ruff check/format on changed files and architecture/
  unit suites. DB-marked integration tests (new `test_branch_authorization.py`
  and schema parity) remain CI-authoritative because PostgreSQL, `argon2`, and
  `psycopg` are unavailable locally.

## Branch-scope enforcement in config handlers and queries (D12 B3, 2026-12-20)
Migration head: **0033**. Permission registry: **80** (no schema change).

- Organization-scoped permission resolution excludes branch-scoped grants
  (`grant.branch_id IS NULL`) for both org and platform chains, so a branch
  grant cannot widen into org or platform authority.
- Config read services (`resolve_effective`, `list_effective_authorized`,
  `list_stored_authorized`) and write handlers (`handle_set_value`,
  `handle_reset_value`) enforce branch scope themselves, not only at the HTTP
  edge. Organization scope requires its organization capability; branch scope
  requires a server-verified `BranchContext` via `iam.authorize_branch`
  (active membership, active branch assignment, branch-scoped grant matching
  the exact branch). Org grants never satisfy branch scope; branch grants never
  satisfy org scope.
- Handlers reject branch scope without `branch_id` and org scope carrying a
  `branch_id`; verified `(org_id, branch_id)` from the branch context drive
  locking, INSERT/UPDATE, and audit attribution.
- `ConfigValueRepository` rejects malformed scope shapes and filters every
  get/lock/list by exact `(scope, organization_id, branch_id)`, so no branch
  query can widen to a NULL branch or another branch.
- ADR-029 §3.5 boundary: org warehouse management remains organization-scoped
  (no branch-scoped warehouse permission exists; config is the only implemented
  branch-scoped resource). No API route changes in B1–B3 per ADR-029 §4, so
  branch-scoped route adoption remains deferred; the existing edge guard is
  stricter, not wider.
- Updated existing branch config tests (`test_config_scope_policy.py`) to use
  real assignment plus branch-scoped grants and added
  `test_branch_config_authorization.py` covering direct-handler invocation,
  org-grant non-inheritance, missing/invalid branch scope shapes, cross-branch
  denial, revoked grant/assignment, and repository filtering.
- Local checks executed: ruff check/format and architecture/unit suites.
  DB-marked integration tests remain CI-authoritative because PostgreSQL,
  `argon2`, and `psycopg` are unavailable locally.

## Branch migration preservation proof (D12 B4, 2026-12-21)
Migration head: **0033**. Permission registry: **80** (no schema change in B4).

- Migration 0033 (added in B2) is the single forward-only branch migration: it
  adds the nullable `iam.grant.branch_id` and `iam.user_branch_assignment`
  without modifying existing rows, so every pre-existing grant remains
  organization-scoped (`branch_id IS NULL`) and no org-scoped permission
  widens into branch authority.
- Added `tests/integration/test_branch_migration.py` (owner-role scratch DBs):
  - Fresh database: upgrades to 0033, verifies branch table/column/constraints/
    indexes and seeded branch capability codes, confirms no assignments or
    branch grants exist, and confirms an org-scoped grant holding
    `config:branch.read/update` still yields empty branch permissions and
    `authorize_branch` denial even after an assignment is added.
  - Populated database: seeds data at 0032 (users, org, branch, custom org
    role, system org role, platform role, memberships, grants, config values),
    upgrades to head, and verifies every existing grant stayed
    `branch_id IS NULL`, role-permission mappings were unchanged (only the two
    `iam:branches.*` permission rows were added), existing permission codes
    and config rows were preserved, `resolve_permissions` returns exactly the
    pre-upgrade org permission set, and `resolve_branch_permissions` stays
    empty with/without assignment because no branch-scoped grant exists.
- Local checks executed: ruff format/check and architecture docs-consistency
  tests. DB/legacy-upgrade tests remain CI-authoritative because PostgreSQL is
  unavailable locally.

## Cross-branch isolation tests (D12 B5, 2026-12-21)
Migration head: **0033**. Permission registry: **80** (test-only batch; no
runtime or schema change).

- Added `tests/integration/iam/test_branch_isolation.py` (real PostgreSQL):
  - HTTP cross-branch isolation (`TestClient` + real sessions): branch A actor
    with organization + branch A authority can read/write branch A, while
    branch B `resolve`, `effective`, `values`, PUT and DELETE all return 403
    `iam.forbidden`, do not leak branch B's value/row id, and leave branch B's
    row unchanged. Unknown and foreign-organization branch IDs return the same
    problem fingerprint as an unassigned branch (no existence oracle). Explicit
    branch scope without `branch_id` returns 422; org `resolve` without
    `branch_id` returns the default, never a branch value.
  - Branch-only actors are denied at the org-gated config HTTP edge (ADR-029
    §4), and organization-only actors cannot read or write any branch while
    their org-scope operations still succeed.
  - Nested resource: a branch-only actor assigned to branch A cannot list,
    create, or deactivate a warehouse nested in branch B through HTTP or direct
    org warehouse handlers (including forged branch-capability claims). A
    separate test records that `org:warehouses.*` remains organization-scoped
    per ADR-029 §3.5, so an org warehouse reader without branch assignment can
    still list org warehouses.
  - Privilege escalation: a branch-scoped grant holding elevated codes
    (`iam:users.create`, `iam:roles.create`, role-permission assign,
    role/membership grant, branch config) resolves to empty organization
    permissions; direct IAM commands deny and create no user/role/grant.
  - Direct handler invocation: even a forged `AuthorizationContext` claiming all
    org/branch config capabilities cannot write, reset, resolve, list effective,
    or list stored branch B data; mismatched org parameter vs verified branch
    org is denied; foreign/unknown branches denied without writes.
- Added `tests/concurrency/test_branch_isolation_concurrency.py` (real
  PostgreSQL, one connection per thread/session):
  - Same user concurrently updates branch A and branch B: thread A is paused
    after locking its branch row while thread B commits its own branch write
    without blocking; final values/versions stay isolated per branch.
  - Committed revocation of a user's branch assignment is observed immediately
    by the next handler call on the already-open session and on a fresh session;
    writes are denied and the earlier authorized row is preserved.
  - Committed revocation of the branch-scoped grant similarly denies the next
    call across connections and preserves the row.
- Local checks executed: ruff format/check and `compileall`. Local integration
  collection is blocked by the known missing `argon2` module; DB/concurrency
  suites are CI-authoritative because PostgreSQL, `argon2`, and `psycopg` are
  unavailable locally.

## Per-source login throttling (Workstream 3 P11C-10, 2026-12-21)

Migration head: **0034** (`0034_login_source_throttling.py`). Permission registry:
**80** (unchanged; migration seeds no new capabilities).

- Replaces global per-account lockout with per-source (account + source digest)
  throttling, resolving OPEN-ISSUES P11C-10. One client source can lock only
  itself out for an account; legitimate users on other sources are unaffected.
- Added `iam.login_throttle` table (PK: user_id + source_hash), keyed by SHA-256
  digest of the normalized client IP. Raw IP is never stored.
- Legacy `iam.user.failed_login_count`/`locked_until` columns become inert after
  migration 0034; all existing lock state is cleared on upgrade.
- `AuthService.login` locks `iam.user` then `iam.login_throttle` (canonical lock
  order), takes every counter/lockout decision inside the critical section, and
  clears only the successful source's throttle row.
- `scripts/provision_ci_roles.py` grants `iam.login_throttle` (SELECT, INSERT,
  UPDATE, DELETE) to `pyrb_app`; `pyrb_report` has no read on it.
- Test coverage: `tests/integration/iam/test_lockout.py` (source isolation,
  expired lock fresh window, IPv6 canonicalization), `test_lockout_rollback.py`
  (transaction safety), `test_password_rehash.py` (inert legacy lock), 
  `concurrency/test_scenario_r3_failed_login.py` (no lost increments),
  `integration/test_schema_parity.py` (ORM vs live schema), 
  `unit/iam/test_orm_metadata.py` (constraint names),
  `unit/iam/test_provision_ci_roles.py` (least-privilege grants + reporting
  exclusion guardrail).
- Local checks: ruff check/format, compileall, architecture/unit suite
  (503 passed). DB/concurrency tests CI-authoritative (no PostgreSQL/argon2
  locally).

## Auth residual decision: single-worker + trusted proxy (Workstream 3 P11C-11, 2026-12-21)

Migration head: **0034**. Permission registry: **80** (documentation/docstring
only; no runtime behavior or schema change).

- Chose **documented single-worker deployment + trusted-proxy configuration**
  over shared limiter storage. `TokenBucket` stays in-process per ADR-010.
- Why: single-host deployment target; ADR-010 already accepts in-process
  limiting initially; shared storage would add new infrastructure/dependency
  (e.g. Redis) outside this workstream. Failed-login throttle state is already
  DB-backed (`iam.login_throttle`, migration 0034); only the login request
  token bucket is per-worker.
- Contract recorded in `docs/guides/getting-started.md`: exactly one uvicorn
  worker (no `--workers > 1`, no multiple app replicas); bind `127.0.0.1`;
  `--proxy-headers --forwarded-allow-ips 127.0.0.1` (or actual proxy address);
  Caddy is sole ingress and ignores/overwrites untrusted forwarding headers;
  never expose port 8000 directly. Scaling requires shared storage and an
  Accepted ADR.
- Updated `backend/src/pyrb/modules/iam/application/rate_limit.py` docstring,
  `deploy/Caddyfile.example` comment, `docs/project/OPEN-ISSUES.md` P11C-11,
  and `docs/project/P1.1c-AUTH-SESSIONS.md`.
- Live deployment verification remains D11 / Workstream 4; artifacts must
  encode this contract.
- Local checks: ruff check/format and architecture/unit tests (no DB required).

## Auth residual decision: read-only idle expiry (Workstream 3 P11C-12, 2026-12-21)

Migration head: **0034**. Permission registry: **80** (no runtime, schema, or
permission change; docstring/docs/tests only).

- Kept the accepted product decision: successful read-only GET/HEAD/OPTIONS
  requests validate the session but do not persist a sliding idle-expiry
  extension. Only successful state-changing requests whose command handler
  commits slide `last_seen_at`/`idle_expires_at`; expired read-only requests
  still commit expiry-driven revocation (P11C-07).
- Rationale: idle expiry tracks active write work rather than an open read tab
  and avoids a session write on every read. Changing it to extend on read
  activity would be a product change requiring explicit review of commit-path
  and read-load effects.
- Recorded in `docs/project/OPEN-ISSUES.md` P11C-12, `docs/project/P1.1c-AUTH-SESSIONS.md`,
  and the `AuthService.validate_session` docstring.
- Added regressions in `tests/integration/iam/test_session_read_maintenance.py`:
  HTTP GET read-only validation leaves persisted `last_seen_at`/`idle_expires_at`
  unchanged; committed state-changing validation slides them.
- Local checks: ruff check/format, compileall, architecture/unit tests (504
  passed). DB tests CI-authoritative (no PostgreSQL/argon2 locally).

## Config setting_value reporting grant review (Workstream 3, 2026-12-21)

Migration head: **0034**. Permission registry: **80** (no schema, runtime, or
grant change).

- Reviewed whether `config.setting_value` JSONB can contain secrets before
  keeping `pyrb_report` table-level SELECT. Current registered catalogue has
  five non-sensitive scalar-string keys validated by the registry; the app write
  path rejects unknown keys and non-string JSON (object/array/number/bool/null).
  Deployment secrets remain in environment/config settings, not config values.
- Limitation recorded: JSONB can physically store arbitrary JSON through a
  direct database write or future definition; `SettingDefinition.sensitive`
  redaction applies only to API/audit views, not database grants. Keeping the
  reporting grant therefore depends on the catalogue having no sensitive key.
  The existing guardrail test in `tests/unit/iam/test_provision_ci_roles.py`
  fails if a sensitive key is added while the grant remains; future sensitive
  keys must first remove the grant or introduce a safe view/projection.
- Added local unit coverage in `tests/unit/config/test_registry.py` (all
  current definitions non-sensitive scalar strings; all validators reject
  non-scalar JSON) and an allowed-report projection check for
  `config.setting_value` in
  `tests/integration/iam/test_provisioned_role_privileges.py`.
- Updated `docs/project/OPEN-ISSUES.md`, the config module charter, and the
  provisioning script comment. Local checks: ruff check/format, compileall,
  architecture/unit tests (505 passed); DB test CI-authoritative (no
  PostgreSQL/argon2 locally).

## D10 abandoned-import expiration (Workstream 2, 2026-12-21)

Migration head: **0035** (`0035_mdm_import_expiration.py`). Permission registry:
**80** (migration 0035 seeds no capabilities).

- Adds the real terminal `expired` import-job state via migration 0035:
  status CHECK includes `expired`, and `mdm.fn_import_job_guard` permits only
  `uploaded`/`preview_ready` -> `expired`; approved/processing/terminal jobs
  cannot become expired or leave expired.
- Extends the existing daily retention operation to apply the owner-approved
  fixed 90-day D10 abandonment window alongside the D1 explicit-window purge.
  Eligibility is job `updated_at` age on `uploaded`/`preview_ready`; job lock
  `FOR UPDATE` in canonical order with recheck under lock prevents racing
  preview/approval from being expired. Approved/processing jobs are never
  expired or purged.
- Expiration records one `mdm.import.expired` audit event per job in the same
  transaction, removes raw payload bytes only (pending rows transition to
  `failed` with `mdm.import_payload_expired`), and preserves job/row/audit
  history.
- API/CLI counters expose abandonment window and expired job/row counts; CLI
  structured output updated; guide cron schedule runs both D1 and D10.
- Updated docs: `OPEN-ISSUES.md`, `PHASE2-DECISIONS.md`, `PHASE3-GATES.md`,
  `PHASE2-INVARIANTS.md`, `docs/guides/getting-started.md`, `mdm/README.md`.
- Tests: integration expiration/audit/rollback/idempotency/eligibility, D10
  concurrency lock/barrier races, fresh/populated migration 0035 coverage, and
  pure policy constants.
- Local checks: ruff check/format, compileall, architecture/unit suite
  (508 passed). DB/concurrency/migration tests CI-authoritative (no
  PostgreSQL/argon2 locally). Live scheduler installation remains D11/operator.

## D11 deployment artifacts (Workstream 4, 2026-12-21)

Migration head: **0035**. Permission registry: **80** (no migration, schema, or
capability change). **Artifacts complete; live HTTPS verification pending
deployment; D11 remains OPEN.**

- Added root `Dockerfile` (non-root `pyrb`, `python:3.12-slim`, libpq5, pinned
  `backend/requirements.lock`), `.dockerignore`, `docker-compose.yml`,
  `.env.example`, `deploy/Caddyfile`, and `backend/src/pyrb/worker.py`.
- Compose services: `postgres` (17, private volume), one-shot `migrate` (alembic
  upgrade head then least-privilege role provisioning via
  `scripts/provision_ci_roles.py`), `app` (private port 8000, single uvicorn
  worker, production settings, app role), minimal `worker` (config/DB check,
  lifecycle logs, signal wait), and `caddy` (sole published 80/443 ingress,
  automatic HTTPS for `PYRB_SITE_ADDRESS`, 1 MiB request_body limit, security
  headers).
- Trusted-proxy/client-IP: app port not published; private Compose bridge
  `172.30.0.0/24`; Caddy static IP `172.30.0.10`; app command uses
  `--workers 1 --proxy-headers --forwarded-allow-ips 172.30.0.10`. P11C-11
  single-worker contract preserved; scaling still requires shared limiter
  storage and Accepted ADR.
- Added `docs/guides/deployment.md` with topology, `.env` prerequisites, deploy
  commands, security boundaries, and exact D11 operator verification command:
  `python scripts/verify_ingress_limit.py --base-url https://<domain>`.
  Expected success exit 0 output: `http_status=413 host=<host> loopback=False`
  plus `INGRESS_VERIFIED: the deployed ingress rejected the oversized body.`;
  application-only/loopback/no rejection exit 2 (NOT PROVEN); unreachable exit 1.
- Recorded live status in OPEN-ISSUES, PHASE2-DECISIONS, PHASE3-GATES,
  PHASE2-CLOSURE, architecture deployment/directory docs, getting-started, and
  rate_limit/main docstrings. D11 is NOT closed; operator must deploy and run
  the public HTTPS probe and record exact output/URL/config/commit.
- Added static tests in `tests/architecture/test_deployment_artifacts.py` and
  worker unit tests in `tests/unit/platform/test_worker_entrypoint.py`.
- Local checks: ruff check/format, compileall, architecture/unit suite
  (516 passed); Docker build/Compose runtime and live HTTPS verification are not
  executable in this Termux environment and remain operator/CI-static only.

## P3.1 procurement contracts and purchase orders (2026-12-21)

Migration head: **0036** (`0036_procurement_contracts_purchase_orders.py`).
Permission registry: **95** capabilities (88 organization-scoped, 7
platform-scoped; migration 0036 seeds 15 procurement capabilities).

- Added full `procurement` module (domain/application/infrastructure/api) with
  lazy facades, import-linter domain-purity contract, composition-root router
  and Alembic metadata registration.
- Added `procurement.contract`, `contract_line`, `contract_revision`,
  `purchase_order`, `purchase_order_line`, `document_sequence`, and
  `idempotency_record` with org-scoped composite FKs, active branch validation,
  immutable approved revision snapshots, server-calculated line/document
  amounts, and Decimal `NUMERIC(18,3)`/`(18,6)`/`(18,2)` precision.
- Implemented lifecycle state machines, draft editing, explicit submit/approve/
  issue/cancel/close commands, controlled amendments, live concurrency-safe
  contract allocation (approved/issued consume; cancellation releases;
  tolerance explicit; opposing quantity reductions rejected), atomic document
  numbering, and optional create idempotency keys. Every mutation records
  same-transaction audit events from the central catalogue.
- Documented decisions/ambiguities in `REMEDIATION.md` and the module README:
  P3.1 permissions are organization-scoped while branch_id is required and
  validated (ADR-029 branch-grant provisioning remains deferred); create and
  approve are distinct capabilities but same-actor approval is permitted; no
  fiscal-period coupling (no ledger posting); universal dimension conversion
  snapshot only; goods products only; no receipts/inventory/accounting.
- Added pure unit tests for calculation/rounding/snapshots/allocation/lifecycle/
  validation; HTTP integration tests for lifecycle, audit, permissions,
  org isolation, filters, idempotency, amendments, supplier deactivation, and
  maund/kg conversion; concurrency proof tests for over-allocation, numbering
  races, and approve-vs-cancel.
- Local verification: ruff check/format, compileall, architecture/unit subset
  (DB/argon2-dependent integration/concurrency remain CI-authoritative because
  this Termux environment lacks PostgreSQL/argon2/psycopg).
- P3.1 status: CI run `50853866212` on `dfb510e` passed Python 3.12/3.14 +
  PostgreSQL 17 (527 unit/architecture, 446 integration/db, 63 concurrency,
  5 legacy-upgrade, 1031/1031 marker-union, 0 skipped). READY FOR INDEPENDENT
  REVIEW; owner acceptance not claimed.


## P3.4 paddy receiving and purchase receipts (2026-12-23)

- IMPLEMENTED locally (static/unit/architecture checks); PostgreSQL integration,
  concurrency, migration, least-privilege and CI evidence pending. Do not treat
  P3.4 as independently accepted or CI-verified until the full CI run executes
  and is recorded here.
- Scope delivered: migration `0041` creates the minimal approved inventory
  receiving subset (`inventory.lot`, `inventory.stock_transaction`,
  `inventory.stock_movement`, `inventory.stock_balance`) and
  `procurement.purchase_receipt`, extends `document_sequence` with
  `purchase_receipt` (`PR-YYYY-NNNNNN`), seeds 6 organization-scoped
  capabilities (registry total 125), and adds append-only/immutability triggers,
  composite tenant/branch FKs, quantity/status checks, active-source uniqueness,
  and inventory source-movement uniqueness.
- Receipt lifecycle: `draft -> posted`, `draft -> cancelled`, `posted ->
  reversed`. Draft creation/update/cancel do not affect inventory or
  procurement progress. Posting revalidates finalized/non-voided weighbridge
  evidence, finalized authoritative accepted/conditionally-accepted quality
  decision, commitment status/supplier/material/branch agreement, remaining
  quantity/tolerance, and explicit destination warehouse/location under locks;
  creates one lot per receipt plus receipt transaction/movement/balance in the
  same transaction; updates receipt status and audits atomically. Reversal
  creates a compensating negative movement and refuses insufficient/reserved
  inventory.
- Quantity semantics: `physical_quantity = inventory_quantity` = P3.2 canonical
  KG net load; `quality_adjusted_quantity` and the pinned P3.3 policy/deduction
  snapshot are preserved separately. Physical inventory never shrinks because of
  a commercial quality deduction. One active (`draft`/`posted`) receipt per
  ticket/authoritative decision; partial receipt of one physical load is not
  supported; multiple deliveries against a commitment are tracked live from
  posted receipts (reversed receipts excluded).
- API: `POST/GET /api/v1/procurement/purchase-receipts`,
  `GET/PATCH /purchase-receipts/{id}`, `POST .../{id}/post`,
  `POST .../{id}/cancel`, `POST .../{id}/reverse`; bounded list filters; strict
  request schemas reject unknown/protected fields; create/post/cancel/reverse
  support `Idempotency-Key`; audit events
  `procurement.purchase_receipt.{created,updated,posted,cancelled,reversed}`.
- Documented boundaries: inventory module is the minimal receiving/reversal
  subset only (no issues, transfers, reservations, counts, adjustments,
  production, or valuation); P3.4 scope is paddy receiving with one lot per
  posted receipt (`stage_code='paddy'`, `condition_code='unrestricted'`);
  contract-line tolerance applies to contract-line quantity, PO-line receipt
  limit is strict ordered quantity converted by snapshot mass factor (both
  enforced when both exist); branch-level grant provisioning remains deferred
  (ADR-029 / D12 B3); no P3.5 settlement/payments/AP/GL/tax implemented.
- See `backend/src/pyrb/modules/procurement/README.md` and
  `backend/src/pyrb/modules/inventory/README.md` for full model, lifecycle,
  concurrency, API, and handoff details.

## Phase 3 final audit (2026-12-27)

Final audit baseline was `a57a346` on `main`; findings register, fix commits,
verification evidence, D10/D11 status, and final decision are in
`REMEDIATION.md` and `docs/phase-3/PHASE_3_AUDIT_REPORT.md` /
`docs/phase-3/PHASE_3_ACCEPTANCE_CHECKLIST.md`. Verdict: **NOT READY**.
All 29 repository-actionable confirmed findings are FIXED with regression tests
(final code CI run `52126102930` on `7d09746` green: 617/582/111/8,
marker-union 1305/1305, 0 skipped; Compose/Dockerfile/Caddy validation passed).
Six operational/governance gates remain BLOCKED: D11 live HTTPS ingress
verification (F-33), backup/restore rehearsal (F-31), D10 scheduling and
external monitoring/alerting (F-30/F-32), D12/ADR-029 owner disposition and
branch-grant adoption (F-19), plus separate security review (F-34). Phase 4
must wait.
