# PackYoRiceBag P0.3 - Database Architecture and Migration Strategy

Phase: P0.3 (specification only; no database, no migrations, no ORM models, no code).
Issued: 2026-12-03. Root: pyrb. Authority: P0.1 architecture -> P0.2 repository -> P0.3 database.

Evidence tags: [V] verified documented behaviour; [R] recommendation; [A] provisional assumption;
[O] open, requires field/accountant/legal validation; [T] behaviour requiring reproducible test.

| File | Deliverable |
|---|---|
| 01-decision-extraction.md | D1 P0.1/P0.2 constraints |
| 02-platform-spec.md | D2 PostgreSQL platform, extensions, config |
| 03-logical-organization.md | D3 schemas, ownership, roles |
| 04-types-naming.md | D4 identifiers, types, precision, naming |
| 05-integrity-relationships.md | D5 keys, constraints, immutability |
| 06-inventory-persistence.md | D6 inventory ledger, balances, dimensions |
| 07-production-persistence.md | D7 production, mass balance, genealogy |
| 08-financial-persistence.md | D8 GL, posting enforcement, valuation |
| 09-transactions-concurrency.md | D9 isolation, locking, idempotency, races |
| 10-org-isolation.md | D10 organization/branch isolation |
| 11-sqlalchemy-conventions.md | D11 SQLAlchemy conventions |
| 12-alembic-framework.md | D12 Alembic migration framework |
| 13-indexing-performance.md | D13 indexing and reporting performance |
| 14-audit-retention.md | D14 audit, history, retention |
| 15-backup-recovery.md | D15 backup, RPO, RTO, restore |
| 16-testing-strategy.md | D16 database testing + invariant catalogue |
| 17-database-adrs.md | D17 database ADRs |
| 18-risk-register.md | D18 unresolved issues and risks |
| 19-readiness-checklist.md | D19 readiness checklist |
| 20-final-verdict.md | final recommendation, guarantees, verdict |

This phase decides database engineering strategy. It does NOT produce a final production schema.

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
