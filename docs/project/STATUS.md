# Project Status

Current phase: P1.2 security remediation - Batch 6 documentation reconciliation.
Last completed phase: P1.2 Batches 1-5 authored (R1-R9 code changes, NOT fully verified).
Current scope: Reconcile documentation with actual implementation state.

Approved decisions: ADR-001..008, 010..012, 014, 015; DB-002..008, 010, 011, 014;
QA-001..006, 008; ADR-017; ADR-018; ADR-019 (refined by 020/021); ADR-020; ADR-021.
Proposed or deferred: ADR-009, ADR-013, ADR-016, ADR-P0F1-001, DB-009, DB-012,
DB-013, QA-007, QA-009.

Open issues: see OPEN-ISSUES.md and docs/project/P1.2-DECISIONS.md.

P1.2 Remediation Status:
- R1 (cross-org user admin): REWORKED per D-A. Platform capability required. Batch 3.
- R2 (reactivated sessions): FIXED. Deactivation revokes all sessions. Batch 1.
- R3 (concurrent lockout): FIXED. FOR UPDATE + post-hash critical section. Batch 2.
- R4 (assign/revoke split): FIXED. Separate capabilities enforced in application layer. Batch 4.
- R5 (membership grant cascade): FIXED. Revocation cascades per ADR-021. Batch 4.
- R6 (migration imports): MITIGATED. Frozen catalogue contract test. Batch 5.
- R7 (ORM metadata drift): FIXED. Constraints and indexes reconciled. Batch 5.
- R8 (scope trigger concurrency): FIXED. Immutability triggers in migration 0005. Batch 5.
- R9 (last_seen monotonic): FIXED. FOR UPDATE + strict-advance predicate. Batch 1.
- R10 (documentation): THIS BATCH. Reconciling now.

Verification status: Code changes authored for R1-R9. Unit/architecture tests pass
locally (38 tests). DB-marked and concurrency tests require PostgreSQL 17 and run in CI.
P1.2 is NOT ACCEPTED until all acceptance criteria are met with executed test evidence.

Known failures: No unresolved test failures in the fast subset. DB tests unexecuted locally.
Next task: Push all changes, run full CI pipeline on Python 3.12 and 3.14 against
PostgreSQL 17, review results, then perform independent re-review of IAM workflows.
Environment: Termux, Python 3.14.10, ruff is a Termux binary, PostgreSQL absent locally.
Branch: main. HEAD includes P1.2 remediation batches 1-6.
