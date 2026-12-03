# PackYoRiceBag P0.4 - Testing Strategy, QA and CI/CD

Phase: P0.4 (final foundational specification; no tests, workflows, CI files, or code created).
Issued: 2026-12-03. Root: pyrb.
Authority chain: P0.1 architecture -> P0.2 repository -> P0.3 database -> P0.4 quality system.

Tags: [V] verified/approved decision; [R] recommendation; [A] provisional assumption/target;
[O] open business policy; [T] behaviour requiring empirical verification.

| File | Deliverable |
|---|---|
| 01-decision-extraction.md | D1 P0.1-P0.3 constraints |
| 02-testing-philosophy.md | D2 principles, pyramid, classification |
| 03-tooling.md | D3 framework and toolchain |
| 04-test-organization.md | D4 repository mapping |
| 05-backend-testing.md | D5 unit, domain, application, API |
| 06-database-transaction-testing.md | D6 real PG and transaction verification |
| 07-concurrency-catalogue.md | D7 genuine competing-operation scenarios |
| 08-domain-invariant-catalogue.md | D8 ERP invariant catalogue |
| 09-frontend-e2e.md | D9 frontend and E2E workflows |
| 10-numerical-property.md | D10 property-based and golden vectors |
| 11-security-testing.md | D11 security checks and limits |
| 12-performance-testing.md | D12 workloads and provisional targets |
| 13-test-data.md | D13 fixtures, factories, synthetic mill |
| 14-cicd-architecture.md | D14 pipeline stages and environments |
| 15-quality-gates.md | D15 blocking checks |
| 16-ai-quality-contract.md | D16 agent obligations and reports |
| 17-defect-quality-management.md | D17 severity, coverage, maintenance |
| 18-testing-adrs.md | D18 testing/CI ADRs |
| 19-acceptance-checklist.md | D19 P0.4 acceptance criteria |
| 20-phase0-completion.md | D20 Phase 0 completion report |
| 21-final-verdict.md | final recommendations and verdicts |

Purpose: make future implementation verifiable, reproducible, and safe to evolve.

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
