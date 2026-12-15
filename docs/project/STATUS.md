# Project Status

Current phase: **P2.5 Master Data Governance & Import — AUTHORED, execution
evidence pending.** The authoring agent had no shell, no PostgreSQL and no Git
access; it executed nothing itself. CI is authoritative.

Current scope: P2.5 only. **Phase 3 has NOT begun.**

## Migration chain
Single linear history, head **0029** (mdm import governance). CI exercises fresh
upgrade, downgrade-to-base, re-upgrade, mid-revision (0010) upgrade, AND the
populated-legacy upgrade (`legacy_upgrade`).

## Permission registry
77 registered capabilities: 70 organization-scoped, 7 platform-scoped.
Migration 0029 seeds 6 codes as frozen literals; grants NOTHING to roles.

## Executed verification evidence
- P2.1 / P2.2 / P2.3 / P2.4 CI: **GREEN, owner-reported** (run ids not captured in
  the snapshot; record them — P25-12).
- P2.5 CI runs (3.12 and 3.14 / PG17): `PENDING`.
- P2.5 on-device gates: recorded by the apply script output at apply time;
  anything not printed as PASSED there is NOT verified.

## P2.5 delivered (authored)
- ImportJob / ImportRow with a DB-enforced state machine; preview is a database
  precondition of approval and execution.
- CSV-only pipeline delegating every write to existing P2.1-P2.3 handlers.
- Create-only, preview-gated, per-row transactions; idempotency from existing
  unique constraints; session advisory lock for concurrent execution.
- Read-only governance scan; permission-controlled CSV export with formula
  neutralization; registry-generated templates.
- 11 endpoints; P1.2 auth at edge AND command; ADR-028 active-org writes;
  P1.4 same-transaction audit.

## Open blockers before P2.5 acceptance AND Phase 2 closure
- Full CI evidence for head 0029 on 3.12 AND 3.14 / PG17.
- Owner ratification: P25-01 (scope deferral), P25-02 (transaction semantics),
  P25-03 (advisory-lock deviation), P25-04 (proxy body limit).
- P2.1-P2.4 CI run ids must be recorded (P25-12).
- Existing deployments: provisioning + bootstrap (P25-11).

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless installed; CI is
authoritative. argon2 absence locally produces a documented 4-error mypy cascade
in iam/application/auth_service.py. Run mypy from inside `backend/`.

Next task: owner — run the P2.5 apply script, push, record CI run ids, ratify
P25-xx, then assess Phase 2 closure. Do NOT begin Phase 3 before that.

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
