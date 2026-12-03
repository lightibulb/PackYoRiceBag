# D20. Phase 0 Completion Report

## Phase summary
| Phase | Deliverable | Verdict | Key artefacts |
|---|---|---|---|
| P0.1 | Architecture decisions and technical specification | Complete with gates | 15 ADRs; modular monolith; hybrid inventory ledger; double-entry with deferred trigger; PG outbox/jobs |
| P0.2 | Repository structure and development standards | Complete | monorepo layout; 14 modules + platform; facade rules; naming; AI contract; continuity trio |
| P0.3 | Database architecture and migration strategy | Complete with gates | 14 DB ADRs; schema-per-module; UUIDv7; NUMERIC ladder; composite org FKs; expand-contract |
| P0.4 | Testing, QA and CI/CD specification | Complete with gates | 9 QA ADRs; concurrency catalogue; invariant catalogue; staged CI; quality gates |

## Decisions now firmly established
Modular monolith on FastAPI (sync) + SQLAlchemy 2.0 + Alembic + PostgreSQL; React/Vite SPA with
generated OpenAPI client; schema-per-module with facade-only interaction; append-only inventory
ledger with transactional balances and zero-drift reconciliation; multi-input/output production with
many-to-many genealogy; genuine double-entry with app + deferred-trigger balance enforcement and
posted immutability; READ COMMITTED with ordered row locks and idempotency; app-layer org/branch
scoping plus composite FKs; policies as effective-dated configuration; real-PG testing with genuine
concurrency proofs; staged GitHub Actions pipeline with anti-green-washing gates.

## Outstanding documentation gaps (must be closed, not ignored)
1. PG major pin RESOLVED: PostgreSQL 17 (P0.F.1) — blocks CI environment finalization.
2. Host deployment profile undecided (ADR-013) — blocks backup/RPO finalization and perf calibration.
3. ADR-009 / DB-009 locking acceptance still Proposed — proof suite specified but unexecuted.
4. ADR-008 / DB-008 trigger proofs specified but unexecuted.
5. AVCO backdating/recalculation policy unvalidated (DB-R-05) — accountant memo required.
6. Commercial policy values unvalidated: moisture, katoti, price basis, loss bands, rounding
   (R-01..R-03, R-09, R-21).
7. Statutory retention and tax invoice numbering unvalidated (R-05, R-18).
8. Continuity documents (STATUS.md, HANDOFF.md, OPEN-ISSUES.md) specified in P0.2 D14 but not yet
   created — they are the first artefacts of the next phase.
9. ADR register promotion to docs/adr/ specified but not performed.
10. Module charters (backend/src/pyrb/modules/<m>/README.md) not yet written.

## Readiness for implementation planning
Foundation specifications are coherent, mutually consistent, and sufficiently precise that a coding
agent can implement in controlled stages without re-deciding architecture. Implementation PLANNING
may proceed. Implementation ACCEPTANCE of inventory/finance remains gated on executed proofs.

Recommended next phase (P1.0 planning, NOT started here): create continuity docs and ADR register,
scaffold repository and tooling, establish CI skeleton with the pinned PG major, then implement
platform kernel and iam/org before any inventory or financial module.

<!-- P0F2-JOURNAL -->
## P0.F.2 journal-enforcement correction
Authoritative design: docs/architecture/P0.F.2/01-journal-enforcement-v2.md.
Prior line-only / four-trigger descriptions are superseded. Required coverage:
INSERT-as-posted, draft->posted without line mutation, empty journals, line
INSERT/UPDATE/DELETE, entry_id moves, entry DELETE, TRUNCATE, posted-column edits,
reversed immutability, historical closed-period entries, partial unique source
index, ENABLE ALWAYS triggers, entry-row FOR UPDATE lock, deferred COMMIT
validation, and the 26-scenario acceptance matrix. Tests are specified, not executed.
<!-- /P0F2-JOURNAL -->
