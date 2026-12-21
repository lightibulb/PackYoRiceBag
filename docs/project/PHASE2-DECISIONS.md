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
| D10 | Abandoned `uploaded` / `preview_ready` jobs | **90-day abandonment window implemented in Phase 3 Workstream 2 (migration 0035).** Abandoned pre-approval jobs transition to terminal `expired`, payload bytes are removed, and job/row/audit history is preserved. | **ADOPTED (Phase 3)** |
| D11 | Production ingress request-body limit | Deploy `deploy/Caddyfile.example` through the **actual production ingress** and `scripts/verify_ingress_limit.py` must **PASS against that deployed ingress**. Middleware tests do **not** satisfy this. | **OPEN — deployment verification** |
| D12 | ADR-025 branch-level authorization | **HARD GATE** before Phase 3 procurement/inventory. Organization-level authorization is not a substitute. An approved branch-authorization architecture must be produced first. | **OPEN — hard Phase 3 gate** |

## Two different retention windows — do not conflate

| Population | Window | Applies when |
|---|---|---|
| Retryable rows (`pending` / `failed`) in **terminal** jobs | **30 days** (D1) | Implemented |
| Abandoned **pre-approval** jobs (`uploaded` / `preview_ready`) | **90 days** (D10) | Implemented (migration 0035) |

D1 purges neither `uploaded` nor `preview_ready`, nor `approved` nor
`processing`; that remains enforced in `PURGEABLE_JOB_STATUSES`. D10 separately
expires only `uploaded`/`preview_ready` jobs after 90 days; `approved` and
`processing` are never expired.

## Deployment lifecycle status (Finding 7b clarification)

Deployment artifacts described in architecture docs are a PLANNED target stack, not
yet present in this repository snapshot:

- No `Dockerfile`, no Compose files (`docker-compose.yml`, `compose.cloud.yml`,
  `compose.onprem.yml`), no `worker.py`, no frontend SPA, no e2e Playwright suite.
- `deploy/Caddyfile.example` exists only as a non-deployed ingress template; it is
  referenced by `PHASE2-DECISIONS.md` D11 as production ingress protection to be
  verified via `scripts/verify_ingress_limit.py` against a deployed HTTPS endpoint.
- ADR-013 (single-host Docker Compose: caddy/app/worker/postgres) remains Proposed
  pending host-profile validation (cloud VPS vs on-prem mini-PC + UPS).
- P0.1 D13 / P0.2 D2-D4 / P0.F F-01/F-03 describe the intended end-to-end lifecycle;
  none of the runtime deployment pieces have been built or deployed yet.

Production body-size protection remains UNVERIFIED until the ingress configuration is
deployed and `scripts/verify_ingress_limit.py` exits 0 against the deployed endpoint.
CI least-privilege role/grant assertions prove test-database configuration, not a
production deployment. This status does not block Phase 3 entry; Phase 3 entry is
blocked by D12 branch-level authorization only.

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
