# Handoff — P1R-2 applied, owner verification pending

Phase / branch: P1R-2 closure on `main`. Capture `git rev-parse HEAD` before resuming.

## Stopping point
apply_p1r2.sh applied. Migration head **0024**. The applier ran syntax
compilation and whatever local gates were available; it printed exactly
what was NOT run. PostgreSQL suites and CI are NOT yet executed for P1R-2.

## What only the owner can close
1. `requirements.lock` — `bash scripts/generate-requirements-lock.sh` under
   Python 3.12, then commit. CI now HARD-FAILS without it (deliberate).
2. Push and run the full CI workflow (3.12 + 3.14, PG17). Record run ids in
   STATUS.md. The populated legacy-upgrade step and the marker-union gate
   must both be green.
3. Ratify: ADR-027 (self-revocation ban + break-glass flag), ADR-028 policy
   matrix, /config/keys authentication, identity_digest accepted risk.
4. Re-run scripts/provision_ci_roles.py on any existing deployment after
   migrating to 0024 (new table grants).

## Hard boundary
ADR-025: branch-level authorization is NOT implemented. Phase 1 is
organization-isolated, NOT branch-ready.

## Contract corrections (documented, not weakenings)
- test_create_role_succeeds_within_actor_authority: fixture now includes
  ROLE_PERMISSIONS_ASSIGN (new P1 policy).
- test_platform_actor_can_revoke_platform_authority: actor is now a real
  platform administrator (new continuity policy).
- validators: en-USA moved from malformed to well-formed-unregistered.

## Files mid-edit
None.

## Read-first list
1. docs/project/STATUS.md
2. this file
3. docs/adr/ADR-027-platform-continuity-and-break-glass.md
4. docs/adr/ADR-028-inactive-organization-policy.md
5. docs/adr/ADR-025-branch-authorization-deferral.md
6. docs/project/OPEN-ISSUES.md
