# Phase 3 gates

Two different kinds of gate. They must not be conflated.

## ENTRY GATE — D12 branch-level authorization (HARD)

**Phase 3 procurement/inventory work may not begin until this is approved.**

ADR-025 deferred branch-scoped authorization. Organization-level authorization is
not branch-level security; `branch_id` filters in read APIs are not security
boundaries.

An **approved** architecture must cover all seven areas:

1. Branch membership and assignment.
2. Server-validated active branch context.
3. Deny-by-default branch permission evaluation.
4. Query enforcement for every read and write, bounded by the authorized branch set.
5. System operations and privileged workflows.
6. Migration strategy preserving existing authority without silent widening.
7. Cross-branch isolation tests, including nested resources and direct handler
   invocation.

Rejected shortcuts: endpoint-only checks; treating an org-wide grant as branch
authority; declaring the gate met because organization isolation tests pass.

Status: **OPEN**. A proposal is not an approval.

## FEATURE GATE — D10 abandoned-import expiration (WITHIN Phase 3)

**This is NOT an entry gate.** D10's implementation *is* Phase 3 work, so
requiring it before Phase 3 would be circular. The previous wording was wrong
and is corrected here.

- The 90-day abandonment window is **owner-approved policy**.
- Its implementation is **scheduled inside Phase 3**.
- It must be completed and verified **before any Phase 3 feature is enabled that
  relies on automatic abandonment expiry**.
- **Status: IMPLEMENTED (2026-12-21) — owner review/acceptance pending.**
  Migration `0035_mdm_import_expiration.py` adds the explicit terminal `expired`
  job state and legal transitions; the existing daily retention operation
  expires abandoned `uploaded`/`preview_ready` jobs after the fixed 90-day
  window under the parent-job lock, records same-transaction audit, and removes
  only payload bytes while preserving job/row/audit history. Fresh and populated
  migration tests plus integration/concurrency coverage are in CI.

Phase 3 delivery requirements for D10:

1. An explicit terminal `expired` job transition — a real lifecycle state.
2. Auditable expiration in the same transaction as the transition.
3. Lifecycle-safe concurrency using the established lock order.
4. Preservation of `ImportJob`, `ImportRow` and audit metadata; only payload bytes
   are removed.
5. A forward-only migration tested on fresh **and** populated databases.

## Not a Phase 3 gate

**D11 production ingress verification** is a deployment action. It does not block
Phase 3 design or entry, but production body-size protection remains **unverified**
until `scripts/verify_ingress_limit.py` exits **0** against the deployed https
endpoint. Exit 2 (application-only 413 with platform.request_body_too_large,
or loopback 413) does not close it. Deployment artifacts are complete
(`Dockerfile`, `docker-compose.yml`, `deploy/Caddyfile`, worker entry, and
`docs/guides/deployment.md` with the exact operator command/output); live
verification remains pending actual deployment.

## P3.1 procurement (2026-12-21)

P3.1 is implemented as the procurement commitment layer (contracts and purchase
orders) with migration **0036**. It intentionally stops at commercial
commitments: no gate entry, weighbridge, receipts, inventory, quality deduction,
payments or accounting postings. Verification status is **CI-GREEN; independent
owner review pending.** CI run `50853866212` on `dfb510e` passed Python
3.12/3.14 + PostgreSQL 17 (527 unit/architecture, 446 integration/db, 63
concurrency, 5 legacy-upgrade, 1031/1031 marker-union, 0 skipped). See
`backend/src/pyrb/modules/procurement/README.md` and `REMEDIATION.md`.
