# Final Recommendations and Verdicts

## 1. Recommended testing architecture
Risk-weighted pyramid: deep domain/unit tests for pure invariants; substantial real-PostgreSQL
integration and constraint/trigger tests; a small, genuine multi-connection concurrency suite that
gates inventory and finance acceptance; architecture tests enforcing module boundaries and commit
ownership; focused frontend component tests; exactly six E2E business journeys; scheduled
performance trend. Independent golden vectors and property-based tests protect numerical truth.
Nothing asserting PostgreSQL behaviour ever runs on SQLite or mocks.

## 2. Recommended toolchain
pytest, pytest-cov, pytest-timeout, pytest-xdist, hypothesis, stdlib mock (external ports only),
FastAPI TestClient/httpx, ruff, mypy, import-linter, pip-audit, bandit; Vitest, React Testing Library,
jsdom, user-event, eslint, tsc, npm audit, axe-core; Playwright (CI only); Alembic for migration
tests; PostgreSQL service container at the pinned major (native cluster in Termux).
Mutation testing deferred (ADR-QA-009).

## 3. CI/CD pipeline recommendation
GitHub Actions: cheap gates first (format, lint, types, architecture, unit), then migration
validation, integration/db, concurrency, security/scans, OpenAPI drift, privilege tests, builds,
then E2E on main/release; final gate asserts the union of mandatory markers ran with no unexpected
skip/xfail. No production credentials in CI; deploy secrets isolated to a protected release
environment. Artifacts: reports, traces, hypothesis examples, perf results, release evidence bundle.

## 4. Mandatory quality gates
All checks in D15 are blocking for release: lint/format, types, architecture, unit, migration,
integration/db, concurrency, trigger proofs, security + dependency scans, OpenAPI drift, DB
privileges, builds, E2E, manual acceptance checklist, and verified backup/restore evidence.
Flaky tests are defects; invariant tests are never quarantined; gates are never disabled to ship.

## 5. Critical ERP invariants under test
Zero ledger/balance drift; atomic transfers; no silent negative stock; reservations bounded by
availability; ownership/custody immutable and never commingled with owned stock; custody stock never
valued as an owned asset; multi-input/output mass balance within configured tolerance; abnormal loss
expensed; genealogy acyclic and traceable; every posted journal balances (app + deferred trigger);
posted records immutable; reversals preserve history; duplicate postings/movements/events prevented;
closed periods reject posting; cross-org references and access rejected; migrations preserve history.

## 6. AI coding-agent obligations
Inspect before editing; read the specs; name affected invariants; test alongside implementation;
execute and report exact commands and real results; never weaken tests or assert untested success;
never mock PG or the ledger; never invent policy values; report all changed files, assumptions, and
failures; submit to independent audit — the generating agent's explanation is never evidence.

## 7. Outstanding risks and assumptions
PG pin; host profile; unexecuted ADR-009 concurrency and ADR-008 trigger proofs; AVCO backdating
policy; moisture/katoti/price-basis/loss-band/rounding values; retention and tax numbering law;
provisional performance targets; deferred RLS and MFA; deferred mutation testing; Termux cannot run
Docker/Playwright (CI authoritative). All remain visible in OPEN-ISSUES with R-xx / DB-R-xx ids.

## 8. P0.4 readiness verdict
COMPLETE WITH GATES. Specification issued; no tests, workflows, CI files, or code created.
Acceptance requires owner confirmation of the PG pin and of the next phase scope.

## 9. Phase 0 completion verdict
PHASE 0 COMPLETE. P0.1-P0.4 form a consistent, traceable foundation: architecture, repository,
database, and quality system are mutually aligned, with every unresolved item explicitly registered
rather than silently assumed. The project is READY FOR IMPLEMENTATION PLANNING.
Implementation of inventory and finance must not be accepted until the concurrency and journal-
balance proof suites have actually been executed and passed on the pinned PostgreSQL major.
No implementation work is started by this document.

<!-- P0F1-ADDENDUM-START -->
## P0.F.1 Reconciliation Addendum
Reconciled by docs/architecture/P0.F1/. T-02 journal status-transition enforcement
+ empty-journal rejection + direct-SQL bypass + 12-scenario matrix (specified, not
executed). T-01 UUIDv7 via uuid6 (ADR-P0F1-001 Proposed). F-05 PG17 authoritative
(DB-001 Accepted). T-04 docs/adr/ planned not actual. T-05 tree labeled TARGET.
T-03 NumberSeries disambiguated. T-06 pg_stat_statements two-step provisioning.
Accepted ADRs preserved; ADR-009/013, DB-009/012/013, QA-007 remain Proposed/Deferred.
No business-policy value validated. No implementation claimed.
<!-- P0F1-ADDENDUM-END -->

<!-- P0F2-ADDENDUM-START -->
## P0.F.2 Technical Closure Verification Addendum
Journal enforcement superseded by P0.F.2/01 (INSERT-posted, entry DELETE, TRUNCATE,
entry_id moves, reversed immutability, closed-period historical, partial unique
source index, ENABLE ALWAYS, entry-row lock, 26-scenario matrix; tests NOT executed).
PostgreSQL 17 mandatory throughout P0.3/P0.4; DB-001 Accepted. UUIDv7 ADR-P0F1-001
remains PROPOSED pending dependency verification. pg_stat_statements privileges and
configuration corrected (superuser install; pg_read_all_stats; restart for max).
Actual repository inventory generated; committed execution logs removed; manifests
rebuilt. Phase 0 NOT FROZEN. See P0.F.2/07-verification-report.md.
<!-- P0F2-ADDENDUM-END -->
