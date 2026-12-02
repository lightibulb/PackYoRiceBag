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
