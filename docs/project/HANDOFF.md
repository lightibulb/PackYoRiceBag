# Handoff — P1 remediation complete, owner actions pending

Phase / branch: P1 remediation on `main`. Capture `git rev-parse HEAD` before resuming.

## Stopping point

Batches A–M delivered. Migration head **0023**, single linear history, exercised
upgrade / downgrade-base / upgrade in CI plus an upgrade from mid-revision 0010.

## What works, and how it is known

Owner-reported green CI covering unit, architecture, integration, db, concurrency,
the migration chain, ORM/schema parity, least-privilege runtime proof, and the
marker-union gate. **The authoring agent executed nothing** — every claim rests on
the operator's reported runs.

## What only the owner can close

1. `requirements.lock` — run `bash scripts/generate-requirements-lock.sh` under
   Python 3.12 and commit. The generator refuses any other interpreter.
2. Pin `actions/checkout`, `actions/setup-python`, `actions/upload-artifact` to
   verified commit SHAs. Inventing SHAs would break the workflow.
3. P1R-L9 — decide whether `GET /api/v1/config/keys` stays public.
4. P1R-B5a — decide whether membership revocation becomes idempotent (ADR-021).
5. ADR-016 — ratify or reject the platform observability allowlist.

## Hard boundary

ADR-025: branch-level authorization is **not implemented**. Phase 1 is
organization-isolated, NOT branch-ready. Branch-sensitive P2 modules stay blocked.

## Files mid-edit

None.

## Read-first list

1. docs/project/STATUS.md
2. this file
3. docs/adr/README.md
4. docs/adr/ADR-026-module-facades-and-owner-only-writes.md
5. docs/adr/ADR-025-branch-authorization-deferral.md
6. docs/project/OPEN-ISSUES.md
