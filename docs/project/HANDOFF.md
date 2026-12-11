# Handoff — P2.1 authored (re-audited), applied via script; CI evidence pending

Phase / branch: P2.1 on `main` (uncommitted working tree until the owner commits).
Baseline commit: `f04c216a4fee9a18fbf07859880eed083b235819` (P1R-2, head 0024).

## Stopping point
scripts/apply_p21_parties.sh written and (when run) applied: mdm module,
migration 0025 (new head), 8 permissions, 14 audit actions, 18 endpoints,
13 test files, additive gate extensions, docs. The authoring agent executed
nothing (no shell / no PostgreSQL / no Git). The script runs on-device gates
and prints exactly what passed and what was NOT RUN.

## Re-audit fixes baked into this build (do not regress)
F1 demote->FLUSH->promote for primary contacts/addresses (unit-of-work emits
INSERT before UPDATE; staging-only violates the partial unique index).
F2 response-model ordering (no Pydantic forward refs). F3 route imports.
F4 contact/address error classes. F5 child organization_id FK indexes.
F6 coded sort/role guards. F7 local ORM<->migration name gate. F8 explicit
db/concurrency markers.

## What works, and how it is known
Only what the apply script printed as PASSED on this device, plus whatever CI
confirms. DB/concurrency/legacy claims require CI run ids recorded in STATUS.

## Next concrete step (single task)
Push the branch; record CI run ids (3.12 + 3.14 / PG17) in STATUS.md; then
ratify P21-02/03/05/06 and re-run provision_ci_roles.py + org-admin bootstrap
on any existing deployment.

## Files mid-edit
None (script is idempotent; re-run with PYRB_P21_FORCE=1 after partial failure).

## Read-first list
1. docs/project/STATUS.md
2. this file
3. backend/src/pyrb/modules/mdm/README.md
4. docs/adr/ADR-025 / ADR-026 / ADR-028
5. docs/project/OPEN-ISSUES.md (P21-xx)
