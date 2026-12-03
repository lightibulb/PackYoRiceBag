# Final Recommendation, ADR Summary, Consistency Audit, and P0.1 Verdict

## Final architecture recommendation
Adopt the modular monolith specified herein: FastAPI (sync) + SQLAlchemy 2.0 + Alembic +
PostgreSQL, React/TS/Vite SPA, hybrid inventory ledger, deferred-enforced double-entry GL,
policy-driven commercial/costing/tax configuration, PG-backed outbox/jobs, single-host Compose
deployment with host profile pending site validation. This is the architectural authority for
all subsequent phases. Deviations require a new ADR.

## ADR summary
| ADR | Title | Status |
|---|---|---|
| 001 | Modular monolith + selective DDD | Accepted |
| 002 | FastAPI + sync SQLAlchemy | Accepted |
| 003 | React + Vite SPA | Accepted |
| 004 | PostgreSQL | Accepted |
| 005 | Module boundaries / write ownership | Accepted |
| 006 | REST + command sub-resources | Accepted |
| 007 | Hybrid inventory ledger | Accepted |
| 008 | Double-entry + deferred enforcement | Accepted (proof tests are a release gate) |
| 009 | READ COMMITTED + ordered row locks | **Proposed** — gated on concurrency proof suite |
| 010 | Sessions + RBAC + branch scoping | Accepted |
| 011 | SQLAlchemy + Alembic discipline | Accepted |
| 012 | PG outbox/jobs, no broker | Accepted |
| 013 | Single-host Compose; profile C vs L | **Proposed** — gated on site survey (R-11) |
| 014 | App-layer tenancy; RLS | Accepted (RLS sub-decision Deferred) |
| 015 | Policies as configuration | Accepted principle; values Deferred (R-01..R-10) |

## Unresolved decisions (must not be invented by implementers)
Commercial: R-01 moisture, R-02 katoti, R-03 price basis, R-07 commingling, R-09 loss bands.
Legal/accounting: R-04 WHT timing/classification, R-05 tax/e-invoicing/numbering, R-06 toll/amanat,
R-08 overhead absorption, R-10 export landed cost, R-18 retention, R-21 rounding, R-22 FX.
Site/technical: R-11 deployment profile, R-12 weighbridge protocol, R-13..R-16 performance proofs,
R-17 Urdu UI.

## Risks requiring validation before dependent phases
Highest priority: R-11 (deployment gate), R-04/R-05 (any tax posting), R-01..R-03 (procurement
posting), R-13 (ADR-009 acceptance), R-19 (AI drift — mitigated by HARD CI gates from day one).

## Internal architecture consistency audit (performed before issue)
| Check | Result |
|---|---|
| Module boundaries conflict? | PASS — 8 ownership conflicts explicitly resolved (D5); Warehouse→inventory, CostCenter→finance, balances→finance. |
| Every entity has one owner? | PASS — research candidates mapped; additions (PurchaseBill, PartyAccount, ValuationLayer, etc.) recorded with owners; none discarded silently. |
| Inventory ↔ accounting consistent? | PASS — synchronous posting transactions + nightly three-way reconciliation; drift tolerance zero. |
| Multi-output production representable? | PASS — N-input/M-output StageRun, genealogy, typed losses, joint-cost policy objects. |
| Ownership ≠ custody? | PASS — independent dimensions; custody stock quantity-tracked, off-balance; never commingled with owned. |
| Reservations withstand concurrency? | PASS by design (same-row lock); throughput assumption flagged → ADR-009 Proposed with proof gate. |
| Financial corrections without rewriting history? | PASS — reversal+re-issue only; posted immutability at app+DB layers. |
| Multiple branches supported? | PASS — branch-scoped grants, inter-branch in-transit transfers, per-branch numbering. |
| Tax/commercial policies configurable? | PASS — ADR-015; no hardcoded values; [O] register enforced by constraint #26. |
| Affordable/maintainable tech? | PASS — zero paid infra required beyond ~€4–8/mo host or one-time mini-PC; Termux-native dev verified path. |
| Unnecessary abstractions/infra? | PASS — broker/Redis/k8s/GraphQL/ES explicitly rejected with revisit conditions. |
| Coding agent can proceed without guessing? | PASS for architecture; business values intentionally blocked behind [O] register — corrected initial draft inconsistency where costing was described as possibly-async: now fixed to synchronous-only (D8) matching D6 atomicity map. |

## Readiness verdict — P0.1
**COMPLETE WITH GATES.** The architecture baseline is issued and internally consistent.
Proceed to P0.2 (detailed domain/data specification and validation planning) — NOT implementation.
Implementation of inventory/finance cores is additionally gated on: ADR-009 proof suite passing,
ADR-008 trigger proof tests, and policy-value validations for the module being built.
No P0.2 work is started by this document.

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
