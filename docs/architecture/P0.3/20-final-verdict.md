# Final Recommendation, Guarantees and P0.3 Verdict

## Recommended database architecture
One PostgreSQL 17 (fallback 16) database per installation; schema per bounded context; UUIDv7 PKs;
NUMERIC money/qty/rates; composite org FKs + app-layer branch-scoped authorization (RLS deferred);
hybrid append-only inventory ledger + transactional balances with zero-drift recompute; dedicated
many-to-many lot genealogy with DAG checks; policy-aware mass balance; double-entry GL with app +
deferrable constraint trigger balance enforcement and posted immutability; READ COMMITTED + ordered
row locks + idempotency; SQLAlchemy 2.0 sync + Alembic expand-contract; nightly encrypted offsite
backups with quarterly restore drills; real-PG invariant/concurrency/migration tests.

## Major database ADR summary
| ADR | Title | Status |
|---|---|---|
| DB-001 | PG version + extensions | Proposed (pin pending) |
| DB-002 | topology + schemas | Accepted |
| DB-003 | identifiers + numbering | Accepted |
| DB-004 | types + precision | Accepted |
| DB-005 | constraints + immutability | Accepted |
| DB-006 | inventory hybrid ledger | Accepted |
| DB-007 | genealogy + mass balance | Accepted |
| DB-008 | journal balance enforcement | Accepted (proof gate) |
| DB-009 | isolation + locking | Proposed (proof gate) |
| DB-010 | org isolation | Accepted (RLS deferred) |
| DB-011 | expand-contract migrations | Accepted |
| DB-012 | backup + recovery | Proposed (host/RPO pending) |
| DB-013 | historical valuation + backdating | Proposed (accountant pending) |
| DB-014 | roles + privileges | Accepted |

## Approved vs provisional decisions
Approved: topology, schemas, identifiers, types, constraints, inventory ledger, genealogy, journal
enforcement mechanism, org isolation approach, migration discipline, role model.
Provisional: PG major pin, locking acceptance (proof suite), backup profile/RPO, AVCO backdating policy,
all commercial/tax/retention values [O].

## Critical integrity guarantees (design-level; must be proven by tests)
1. Movement ledger reconstructs balances; zero drift.
2. Transfers atomic; no half-written pairs.
3. No silent negative stock; reservations never exceed available.
4. Ownership/custody immutable; custody stock never commingled with owned.
5. Multi-input/output production; mass balance policy-aware; abnormal loss expensed.
6. Genealogy DAG; splitting/merging/reprocessing traceable.
7. Every posted journal balances; posted lines immutable; reversals preserve history.
8. Duplicate postings/movements/events prevented by unique refs + idempotency + inbox.
9. Closed periods reject posting; period close serialized with posters.
10. Cross-org references rejected by composite FKs; access denied by app auth.
11. Migrations preserve history; expand-contract; no startup auto-migrate.
12. Recovery verified by restore drills, not by backup existence.

## Unresolved risks
DB-R-01 PG 17 pinned (RESOLVED); DB-R-02/03/04/09/10 performance proofs; DB-R-05 AVCO backdating; DB-R-06 retention law;
DB-R-07 tax numbering; DB-R-08 host profile; DB-R-11 module role trade-off; DB-R-12 non-txn migration
cleanup; DB-R-13 backup cost; DB-R-14 commingling practice; DB-R-15 loss bands; DB-R-16 rounding;
DB-R-17 FX. Inherited P0.1 R-01..R-22 remain canonical.

## Final self-audit (15 checks, performed before issue)
1 Follows approved architecture? PASS - D1 extraction; no accepted ADR contradicted.
2 Movements reconstructable? PASS - D6 append-only ledger + rebuild.
3 Balances reconcilable? PASS - D6 zero-drift recompute.
4 Multi-input/output production? PASS - D7.
5 Genealogy split/merge/rework? PASS - D7 dedicated relation + DAG.
6 Balanced postings enforced? PASS - D8 app + deferred trigger (not plain CHECK).
7 Posted financials immutable? PASS - D5/D8 triggers + grants + reversal-only.
8 Concurrent reservations/issues safe? PASS by design - D9; acceptance gated on proof suite.
9 Duplicate requests prevented? PASS - D9 idempotency + unique refs + inbox.
10 Organizations isolated? PASS - D5/D10 composite FKs + app auth; org_id alone insufficient.
11 Migrations evolve without destroying history? PASS - D12 expand-contract; irreversible documented.
12 Failed deployment recoverable? PASS - D15 backup before migrate; txn DDL rollback; cleanup plan.
13 Invariants testable on PG? PASS - D16 real-PG mandate + catalogue.
14 Solo-practical? PASS - no broker/Redis/k8s; minimal extensions; one DB.
15 Avoids premature complexity? PASS - RLS deferred; DB-per-org rejected; no per-call SET ROLE.
Correction during audit: P0.2 module-role privilege-test intent clarified (D1 refinement 1, D3,
ADR-DB-014) so grants are not falsely claimed to enforce runtime module boundaries. Commingled
traceability clarified (D1 refinement 2, D6/D7) so lot lineage is not lost when balance lot_id is NULL.

## P0.3 readiness verdict
COMPLETE WITH GATES. Specification issued; no database, migrations, ORM models, or code created.
P0.4 may start only after checklist rows 1-2 and 15 are confirmed. Inventory/finance implementation
acceptance remains gated on ADR-009/DB-009 and ADR-008/DB-008 proof tests. No P0.4 work is started.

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
