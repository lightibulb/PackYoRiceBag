# Handoff — P1 remediation, batches L + M

Phase / branch: P1 remediation on `main`. Capture `git rev-parse HEAD` before resuming.

## Stopping point

Batches A–K delivered. L reconciles documentation and adds an anti-drift
architecture gate. M adds a cross-module adversarial sweep, an error-taxonomy
uniqueness gate, and an audit-action catalogue gate.

## What works, and how it is known

Owner-reported green CI across A–I and K, covering unit, architecture,
integration, db, concurrency, and the migration chain through 0023. **The
authoring agent executed nothing.** J's least-privilege and marker-union gates
have no captured CI result yet.

## What is not verified

- J in its entirety.
- Any test added by L or M, until CI runs them.

## Decisions recorded

ADR-026 (two-tier module facades, owner-only cross-module writes) ratified.
ADR-022 and ADR-023 moved from Proposed to Accepted under the standing owner
remediation directive. ADR-025 keeps branch-level authorization deferred.

## Files mid-edit

None. Both batch scripts self-verify and abort loudly on an unexpected file shape.

## Next concrete step

Push, capture the CI run, and confirm J's `assert_least_privilege.py` and
`assert_test_coverage.py` both passed. Then generate `requirements.lock` under
Python 3.12 and commit it.

## Read-first list

1. docs/project/STATUS.md
2. this file
3. docs/adr/README.md
4. docs/adr/ADR-026-module-facades-and-owner-only-writes.md
5. docs/adr/ADR-025-branch-authorization-deferral.md
6. docs/project/OPEN-ISSUES.md
