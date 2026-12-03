# PackYoRiceBag — P0.1 Architecture Decision & Technical Specification

Phase: P0.1 (Architecture only — NO implementation authority granted by this document set)
Issued: 2026-12-03
Status: Baseline for review. Proposed ADRs must be resolved before dependent implementation.

## Evidence tags used throughout
- [V] Verified — documented behaviour of a chosen technology, or completed domain research.
- [R] Recommendation — architectural decision made in this phase.
- [A] Assumption — provisional working value; must be validated; never hardcode.
- [O] Open — unresolved; requires field/accountant/legal validation; configurability mandatory.

## Document map (reading order)
| File | Deliverable |
|---|---|
| 01-executive-summary.md | D1 Executive architecture summary + style evaluation |
| 02-technology-matrix.md | D2 Technology decision matrix + recommended stack |
| 03-system-context.md | D3 System context diagram |
| 04-container-architecture.md | D4 Container/component diagram |
| 05-bounded-contexts.md | D5 Bounded-context specification + ownership conflict resolutions |
| 06-domain-model.md | D6 Conceptual domain model, aggregates, atomicity map |
| 07-inventory-architecture.md | D7 Inventory dimensions, ledger, balances, reconciliation |
| 08-production-costing.md | D8 Multi-stage production, mass balance, joint costing |
| 09-financial-architecture.md | D9 Double-entry ledger, posting, immutability |
| 10-transactions-concurrency.md | D10 Transaction boundaries, locking, idempotency, failure scenarios |
| 11-api-security-lifecycle.md | D11 API conventions, security, document lifecycle & audit |
| 12-nonfunctional-requirements.md | D12 Measurable / provisional NFRs |
| 13-deployment-operations.md | D13 Deployment, reporting & background processing, growth path |
| adr/ADR-001..015 | D14 Architectural Decision Records |
| 15-risks-open-decisions.md | D15 Risks, assumptions, validation register |
| 16-implementation-constraints.md | D16 Mandatory rules for all future coding agents |
| 17-final-recommendation.md | Final recommendation, ADR summary, audit, readiness verdict |

## Non-negotiable domain truths (from completed research) [V]
1. Physical custody is not ownership.
2. Inventory is multidimensional; dimensions are independent, not a single status enum.
3. Rice milling is multi-input / multi-output; mass balance and joint costing are first-class.
4. Physical deductions and commercial deductions are different and separately typed.
5. Accounting is real double-entry; posted records are immutable; corrections are reversals.
6. A balanced trial balance does not prove stock correctness; three-way reconciliation is required.

## Scope guard
This set decides architecture. It does NOT decide: local moisture/katoti policy values,
Pakistani withholding tax classifications/timing, toll/amanat legal treatment, or export
landed-cost policy. Those are [O] items in file 15 and MUST remain configuration, not code.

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
