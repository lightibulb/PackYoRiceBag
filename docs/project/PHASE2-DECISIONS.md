# Phase 2 decision register

This register records owner decisions. A row is authoritative **only in the
state shown**. Three states are used and must never be conflated:

- **ADOPTED** — approved policy **and** implemented in Phase 2.
- **POLICY APPROVED / IMPLEMENTATION DEFERRED** — the policy *value* is
  approved; the *implementation* is scheduled for a later phase. The row states
  the interim Phase 2 behaviour, which is what the code does today.
- **OPEN** — not satisfied. A deployment verification or a future architecture
  deliverable is outstanding.

## Owner approvals recorded 2026-12-16

The owner approved D10, D11 and D12 with explicit conditions. D10's approval was
conditional on formal recording in this register; **this entry is that record**,
so the 90-day value is now owner-approved *as policy*, not as shipped behaviour.
All other adopted decisions remain authoritative and unchanged.

| ID | Decision | Disposition | Status |
|---|---|---|---|
| D1 | Raw-payload retention window (retryable rows in terminal jobs) | **30 days** | ADOPTED |
| D2 | Purge cadence | **Daily**, off-peak, via `scripts/purge_import_payloads.py` | ADOPTED |
| D3 | Holder of `mdm:imports.retention.manage` | **org_admin only**, attached by the existing bootstrap. Migration 0031 grants nothing. | ADOPTED |
| D4 | Connection pool sizing | **2 connections per active import**; `pool_size >= 2 x concurrent_imports + ordinary traffic`. Suggested `pool_size=10, max_overflow=10`. `pool_size=1` unsupported. | ADOPTED |
| D5 | Import scope: warehouse, storage_location, variant, contact, address, role | **Out of scope** for Phase 2 | ADOPTED |
| D6 | Create-only, CSV-only, synchronous | **Keep** | ADOPTED |
| D7 | Pinned-connection advisory lock | **Deviation ratified** | ADOPTED |
| D8 | Factors `NUMERIC(24,12)` | **Deviation ratified** | ADOPTED |
| D9 | Maund org-defined, never seeded | **Ratified** | ADOPTED |
| D10 | Abandoned `uploaded` / `preview_ready` jobs | **90-day abandonment window implemented in Phase 3 Workstream 2 (migration 0035).** Abandoned pre-approval jobs transition to terminal `expired`, raw payload bytes are removed (pending rows become failed with `mdm.import_payload_expired`), and job/row/audit history is preserved. Practical operational paths: systemd timer templates (`deploy/systemd/pyrb-retention.*`) or the free GitHub Actions workflow (`.github/workflows/retention.yml` + `scripts/run_scheduled_retention.py`) with a least-privilege retention operator; both record success/failed heartbeats visible in `/operations` (HTTP heartbeat route accepts only retention). Installation/GitHub secrets and one real run remain an operator action. | **ADOPTED (Phase 3); deployment scheduling operational gate** |
| D11 | Production ingress request-body limit | **Deployment artifacts complete and live-verified 2026-12-30.** Render frontend is publicly deployed at `https://pyrb-web.onrender.com`; `scripts/verify_ingress_limit.py` exited 0 with `http_status=413 host=pyrb-web.onrender.com loopback=False` and `INGRESS_VERIFIED` (no application problem code). Render API is a private service and PostgreSQL `ipAllowList` is empty. Re-run the probe after ingress changes; record the `/operations` heartbeat as an operator action. Middleware tests and static/CI artifact checks alone do not satisfy D11. | **VERIFIED (2026-12-30)** |
| D12 | ADR-025 branch-level authorization | **HARD GATE** before Phase 3 procurement/inventory. Organization-level authorization is not a substitute. An approved branch-authorization architecture must be produced first. Owner practical direction (2026-12-30): single-branch deployment deferral with organization-scoped procurement/inventory permissions; branch-scoped grants must be implemented before multi-branch expansion. Branch create/activate now enforce the single-active-branch posture (`org.single_branch_posture`, `0cff68b`) as a runtime guard while ADR-029 remains Proposed. | **OPEN — hard Phase 3 gate** (single-branch deferral recorded and guarded; multi-branch expansion blocked) |

## Owner direction recorded 2026-12-30 — practical Phase 3 operating posture

The owner directed the team to proceed with the practical closeout options and
surface them in the operator console:

- **D12 branch authorization:** initial production operates in an explicitly
  restricted **single-branch posture** with organization-scoped
  procurement/inventory permissions. ADR-029 remains Proposed; branch-scoped
  grants are required before onboarding multiple branches with different
  operators. The Operations console shows active branch count and raises a
  warning if more than one active branch exists.
- **D10/D1 retention:** use deployable systemd timer templates
  (`deploy/systemd/pyrb-retention.*`) around the retention CLI and record a
  service heartbeat per run; manual UI run remains available with the retention
  capability. Installation/execution evidence is still an operator action.
- **Backup/restore:** nightly encrypted offsite backup script and systemd timer
  templates (`deploy/systemd/run-backup.sh`, `pyrb-backup.*`), plus a
  heartbeat record after each backup and restore drill. Rehearsal evidence
  remains required; do not mark recovery verified until the drill is recorded.
- **D11 ingress:** scheduled probe template (`deploy/systemd/run-ingress-verify.sh`,
  `pyrb-ingress-verify.*`) records `INGRESS_VERIFIED` or failure output as an
  audit heartbeat. Live verification on a deployed endpoint remains required.
- **F-34 security:** reporting role no longer reads raw import rows or party
  contact/address PII tables; no broad default table privileges for future
  tables; runtime image installs the runtime-only lock. External deployment
  confirmation and a separate security review remain required where noted.
- **Operations console:** `/operations` displays live database/observability
  checks, heartbeat freshness for retention/backup/restore/ingress, and the
  branch authorization posture. It never fabricates evidence for missing
  heartbeats.

## Two different retention windows — do not conflate

| Population | Window | Applies when |
|---|---|---|
| Retryable rows (`pending` / `failed`) in **terminal** jobs | **30 days** (D1) | Implemented |
| Abandoned **pre-approval** jobs (`uploaded` / `preview_ready`) | **90 days** (D10) | Implemented (migration 0035) |

D1 purges neither `uploaded` nor `preview_ready`, nor `approved` nor
`processing`; that remains enforced in `PURGEABLE_JOB_STATUSES`. D10 separately
expires only `uploaded`/`preview_ready` jobs after 90 days; `approved` and
`processing` are never expired.

## Deployment lifecycle status (D11 artifact update, 2026-12-21)

**Deployment artifacts complete; D11 live ingress verification VERIFIED on the deployed Render frontend (`https://pyrb-web.onrender.com`) on 2026-12-30 (`http_status=413 host=pyrb-web.onrender.com loopback=False`, `INGRESS_VERIFIED`, exit 0).**

- Present in this repository: root `Dockerfile` / `.dockerignore` /
  `docker-compose.yml` / `.env.example`, `deploy/Caddyfile` (plus the standalone
  `deploy/Caddyfile.example` template), `backend/src/pyrb/worker.py`, and
  `docs/guides/deployment.md`. Topology is single-host Caddy + app + worker +
  PostgreSQL; app port 8000 is private, Caddy is the only published ingress,
  requests are bounded at 1 MiB, and the worker entrypoint is intentionally
  minimal (no job queue/scheduler yet).
- Still absent: frontend SPA, e2e Playwright suite, and any actually deployed
  production runtime. ADR-013 (single-host Docker Compose) remains Proposed
  pending host-profile validation (cloud VPS vs on-prem mini-PC + UPS).
- Production body-size protection remains **UNVERIFIED** until the stack is
  deployed and `scripts/verify_ingress_limit.py` exits 0 against the deployed
  public HTTPS endpoint. CI least-privilege role/grant assertions and static
  artifact tests prove repository configuration, not a production deployment.
- This status does not block Phase 3 entry; Phase 3 entry is blocked by D12
  branch-level authorization only.

## D12 — required before Phase 3 begins

See `docs/project/PHASE3-GATES.md`. Superficial endpoint-level checks do not
satisfy this gate, and it may not be silently waived.

## D10-SEQ-CORRECTION (gate sequencing)

D10 previously appeared as a Phase 3 **entry** prerequisite while its
implementation was itself deferred to Phase 3 — a circular gate. Corrected:

- **Phase 3 ENTRY gate: D12 only.**
- **D10 is a FEATURE gate inside Phase 3.** It must be completed and verified
  before any Phase 3 feature that relies on automatic abandonment expiry is
  enabled. Until then Phase 2 semantics apply.

The 90-day policy is unchanged and remains owner-approved. The 30-day window for
retryable rows in terminal jobs is unchanged. That sequencing correction itself
introduced no `expired` state; the Phase 3 D10 implementation later added it via
migration 0035.
