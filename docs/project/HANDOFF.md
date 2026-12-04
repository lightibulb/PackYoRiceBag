# Handoff, 2026-12-04 (P1.2 remediation, Batch 6)

Phase, branch, last commit: P1.2 security remediation, main.
Task in progress and stopping point: Batch 6 documentation reconciliation authored.
All ten findings (R1-R10) have code or documentation changes. P1.2 is NOT accepted.

What works (verified how): ruff format, ruff check, mypy (argon2-absence errors only),
and 38 unit/architecture tests pass locally. All source compiles. Migration chain is
structurally valid (0001 through 0005).

What is broken or failing tests: No local failures. DB-marked tests (integration/iam,
concurrency) require PostgreSQL 17 and have NOT been executed locally. CI must verify.

Decisions made this session: ADR-020 (platform account administration, refines ADR-019
decision 3). ADR-021 (membership revocation cascades to grants). D-R4 (assign/revoke
separation). D-C (preserve merged migration 0003, add 0004). D-A (org admins cannot
control global accounts; platform capability required).

Files mid-edit: None. All batch scripts completed.

Environment notes: Python 3.14.10, no PostgreSQL, no libpq, no Rust, venv not created.
ruff is a Termux binary. mypy reports only argon2 import-not-found (deferred to CI).

Next concrete step:
1. git add -A && git commit -m "P1.2 remediation: R1-R10 with ADR-020/021, batches 1-6"
2. git push
3. Review CI results on Python 3.12 and 3.14 against PostgreSQL 17
4. If CI passes: perform cross-cutting security re-review per audit requirement 12
5. If CI fails: fix, re-push, iterate
6. After re-review: update STATUS.md to reflect verified state
7. Owner decides whether P1.2 acceptance criteria are met

Read-first list: docs/project/P1.2-DECISIONS.md, docs/adr/ADR-020*.md, docs/adr/ADR-021*.md,
backend/src/pyrb/modules/iam/README.md, this file, STATUS.md, OPEN-ISSUES.md.
