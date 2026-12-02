# D1. P0.1/P0.2 Decision Extraction

| Source | Decision | Status | P0.3 consequence |
|---|---|---|---|
| P0.1 ADR-001 | modular monolith; no microservices/broker/Redis/k8s | Accepted | one DB; cross-module ACID via single Session |
| P0.1 ADR-002 | Python 3.12 + FastAPI sync; SQLAlchemy 2.0 sync | Accepted | sync Session; no async DB endpoints |
| P0.1 ADR-004 | PostgreSQL 16 or 17 | Accepted | pin one major before P0.4; dev/CI/prod match |
| P0.1 ADR-005 | 14 modules + platform; schema-per-module; owner-only writes | Accepted | PG schemas mirror modules; facade enforcement |
| P0.1 ADR-007 | hybrid inventory ledger + transactional balances; zero drift | Accepted | movement ledger authoritative; balance rebuildable |
| P0.1 ADR-008 | double-entry; deferred constraint trigger; posted immutability | Accepted (proof gate) | app + deferred trigger balance enforcement |
| P0.1 ADR-009 | READ COMMITTED + ordered row locks | Proposed | locking strategy provisional until proof suite |
| P0.1 ADR-011 | SQLAlchemy 2.0; lazy=raise; Alembic hand-reviewed; expand-contract | Accepted | D11/D12 binding |
| P0.1 ADR-012 | PG outbox + jobs; SKIP LOCKED; inbox dedup | Accepted | platform runtime tables; no broker |
| P0.1 ADR-013 | single-host Compose; profile C vs L undecided | Proposed | backup/topology provisional pending site survey |
| P0.1 ADR-014 | app-layer org/branch scoping; RLS deferred | Accepted | composite FKs + app auth; RLS not initial |
| P0.1 ADR-015 | policies effective-dated config; values deferred | Accepted principle | no hardcoded tax/commercial values |
| P0.2 D4 | two persistence patterns (aggregate vs record) | Accepted | mapping only for 12 invariant-critical roots |
| P0.2 D8 | tables singular snake_case; JSON snake_case; NUMERIC ladder | Accepted | D4 naming/precision binding |
| P0.2 D9 | Decimal only; money 18,2; qty 18,3; rates 18,6 | Accepted | no float types; rounding boundaries defined |
| P0.2 D12 | real-PG tests; SQLite forbidden for invariants | Accepted | D16 mandatory |
| P0.2 D14 | continuity docs; STATUS single source | Accepted | pin decisions recorded in STATUS |

P0.3 refinements (clarifications, not contradictions):
1. Module DB roles: per-module NOLOGIN roles exist for grant verification; runtime role is member
   of all module roles because cross-module single-transaction orchestration requires it. Therefore
   DB grants alone do NOT enforce module write ownership at runtime; import-linter + AST + facade
   tests are primary. Reporting role is genuinely read-only. This realizes P0.2 privilege-test intent
   without pretending grants solve application boundaries.
2. Commingled traceability: lot records always exist for genealogy; balance lot_id may be NULL when
   stock is commingled. Lot records carry lineage; balance carries quantity. Traceability degrades to
   contributing-set, not to nothing.
3. Composite FKs for org consistency are added as referential integrity (not RLS), consistent with
   ADR-014 app-layer authorization.

Still open: PG major pin; ADR-009 proof suite; ADR-013 host profile; all policy values [O];
statutory retention [O R-18]; tax invoice numbering rules [O R-05]; AVCO backdating policy [O].
