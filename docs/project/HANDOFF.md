# Handoff — P1R-2 closed, CI evidence PENDING (run ids not supplied)

Phase / branch: P1R-2 closure on `main`. Commit `f04c216a4fee9a18fbf07859880eed083b235819`.

## Stopping point
apply_p1r2.sh + fix-p1r2.sh + fix-lock.sh + fix4.sh + fix-race.sh applied.
Migration head **0024**. Closure script recorded CI evidence and ratified the
four owner decisions on 2026-12-10T16:43:40Z.

## What works, and how it is known
CI runs PENDING (3.12) and PENDING (3.14) against PostgreSQL 17 cover unit,
architecture, integration, db, concurrency, legacy_upgrade, migration chain,
ORM/schema parity, least-privilege proof, OpenAPI, and the marker-union gate.
Local Termux fast subset passed; mypy shows only documented argon2-absence errors.

## Hard boundary
ADR-025: branch-level authorization is NOT implemented. Phase 1 is
organization-isolated, NOT branch-ready. Branch-sensitive P2 modules stay blocked.

## Remaining owner items
- If run ids above are PENDING, supply them and re-run the closure script.
- Confirm requirements.lock + .pyproject.sha256 are committed by the ci lock job.
- Existing deployments: after alembic upgrade head (0024), re-run
  scripts/provision_ci_roles.py as owner.

## Files mid-edit
None.

## Read-first list
1. docs/project/STATUS.md
2. this file
3. docs/adr/ADR-027-platform-continuity-and-break-glass.md
4. docs/adr/ADR-028-inactive-organization-policy.md
5. docs/adr/ADR-025-branch-authorization-deferral.md
6. docs/project/OPEN-ISSUES.md
