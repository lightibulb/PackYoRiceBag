# D17. Database Architecture Decision Records

Format: ID / Title / Status / Context / Options / Decision / Rationale / Consequences / Risks / Revisit.

## ADR-DB-001 PostgreSQL version and extensions
Status: Accepted (pin pending host confirmation).
Context: P0.1 chose PG 16/17; low-cost host; solo dev.
Options: 16, 17, 18.
Decision: PostgreSQL 17 pinned. Fallback to 16 requires explicit superseding ADR.; same major dev/CI/prod; only pg_stat_statements initially.
Rationale: 17 stable soak; 18 newer; minimal extensions.
Consequences: pin recorded in STATUS before P0.4; minor patches prompt.
Risks: host offers different major -> fallback 16 with re-test.
Revisit: host choice (ADR-013) or PG EOL planning.

## ADR-DB-002 Topology and schemas
Status: Accepted.
Context: multi-org, multi-branch, module boundaries.
Options: one DB one schema; one DB multi-schema; DB-per-org.
Decision: one DB per installation; schema per module; shared DB with org_id/branch_id.
Rationale: single-transaction cross-module ACID; simple ops; cheap.
Consequences: composite FKs + app auth for isolation; no DB-per-org.
Risks: logical fences rely on app enforcement.
Revisit: measured scaling limit or strong tenant isolation requirement.

## ADR-DB-003 Identifiers and numbering
Status: Accepted.
Context: P0.1 UUIDv7; human doc numbers; concurrency.
Options: UUIDv4; UUIDv7; BIGINT identity; DB sequences for docs.
Decision: UUIDv7 app-generated PKs; NumberSeries under advisory xact lock at posting.
Rationale: time-ordered locality; app generation; gapless committed postings.
Consequences: 16-byte overhead; series serialization; doc numbers not credentials.
Risks: tax numbering continuity rules [O R-05].
Revisit: legal numbering validation or measured index overhead.

## ADR-DB-004 Types and precision
Status: Accepted.
Context: money/qty correctness; P0.2 ladder.
Options: float; NUMERIC; integer minor units.
Decision: NUMERIC(18,2) money, (18,3) qty, (18,6) rates; Decimal calc; TIMESTAMPTZ UTC; DATE business.
Rationale: decimal-safe; explicit precision boundaries.
Consequences: no float types; rounding differences posted; display separate.
Risks: commercial rounding values [O R-21].
Revisit: accountant rounding validation or FX requirement.

## ADR-DB-005 Constraints and immutability
Status: Accepted.
Context: posted history; RI; cross-org refs.
Options: app-only; triggers; grants; CASCADE.
Decision: RESTRICT default; no CASCADE on history; composite org FKs; immutability triggers;
INSERT+SELECT grants on append ledgers; TEXT+CHECK/lookup enums (no native ENUM).
Rationale: defense-in-depth; RI without polymorphic FKs.
Consequences: redundant UNIQUE(org_id,id); triggers ship with tests.
Risks: trigger overhead [T].
Revisit: measured overhead or new immutability requirement.

## ADR-DB-006 Inventory hybrid ledger
Status: Accepted (inherits P0.1 ADR-007).
Context: multidimensional stock; concurrency; auditability.
Options: ledger-only; balances-only; hybrid.
Decision: append-only movement ledger authoritative; transactional balance table; zero-drift recompute.
Rationale: fast availability under locks + provable rebuild.
Consequences: all quantity changes via inventory service; bypass is CI violation.
Risks: hot-row contention [T].
Revisit: measured contention -> key sharding (new ADR).

## ADR-DB-007 Production genealogy and mass balance
Status: Accepted.
Context: multi-input/output; splitting/merging/rework.
Options: parent_lot_id; dedicated genealogy; recursive queries.
Decision: dedicated many-to-many lot_genealogy; recursive CTE traversal; DAG cycle check; policy-aware
mass balance in domain; structural DB checks only; no hardcoded yield.
Rationale: traceability + configurable tolerance.
Consequences: commingled lots exist for lineage; balance lot_id nullable.
Risks: cycle-check cost [T]; loss bands [O R-09].
Revisit: field-validated loss bands or deep-lineage performance.

## ADR-DB-008 Journal balance enforcement
Status: Accepted (inherits P0.1 ADR-008; proof gate).
Context: cross-row balance cannot be plain CHECK.
Options: app-only; deferred trigger; posting procedure; event sourcing.
Decision: app aggregate validation + deferrable constraint trigger at COMMIT + immutability trigger +
unique source ref.
Rationale: documented PG mechanism; defense-in-depth.
Consequences: trigger overhead benchmarked; proof tests mandatory.
Risks: trigger misimplementation silently disabled -> CI proof tests.
Revisit: measured overhead -> statement-level redesign.

## ADR-DB-009 Isolation and locking
Status: Proposed (acceptance blocked on PostgreSQL proof suite and contention benchmarks).
Context: reservations/issues/period-close races.
Options: RC+locks; SERIALIZABLE everywhere; optimistic-only; queue-per-key.
Proposed decision (not yet accepted): READ COMMITTED + single-table key FOR UPDATE; post-lock predicate re-check; canonical sorted
multi-key order; advisory xact locks; bounded retry on 40P01/40001 with idempotency.
Rationale: documented primitives; avoids SERIALIZABLE retry storms.
Consequences: D10 scenario suite and contention benchmarks are mandatory acceptance gates.
Risks: lock-ordering sufficiency and throughput UNVALIDATED [T].
Revisit/acceptance: proof suite passes + contention benchmarks meet NFR.

## ADR-DB-010 Organization isolation
Status: Accepted (RLS sub-decision Deferred).
Context: multi-org/branch; P0.1 ADR-014.
Options: app-only; composite FKs + app; RLS; DB-per-org.
Decision: org_id/branch_id + composite FKs + app branch-scoped auth; RLS deferred.
Rationale: DB prevents cross-org refs; app prevents cross-org access; cheap.
Consequences: negative-auth tests mandatory; org_id alone insufficient.
Risks: scoping bug leaks data -> CI tests.
Revisit: multi-org beyond friendly tenants -> prioritize RLS.

## ADR-DB-011 Migration expand-contract
Status: Accepted.
Context: long-lived data; old/new app coexistence; solo dev.
Options: big-bang; expand-contract; reversible-everything.
Decision: single Alembic history; hand-reviewed autogenerate; expand-contract; no startup auto-migrate;
data migrations batched/idempotent; irreversible migrations documented + backup checkpoint.
Rationale: preserves history; safe deployment.
Consequences: CONCURRENTLY ops need autocommit + cleanup plan; downgrade not assumed.
Risks: non-txn ops interrupted -> manual cleanup.
Revisit: measured migration downtime or multi-host rolling deploy.

## ADR-DB-012 Backup and recovery
Status: Proposed (pending host/RPO confirmation).
Context: low-cost; ADR-013 host undecided; RPO/RTO targets.
Options: nightly dump; PITR/WAL; managed backups.
Decision: nightly encrypted offsite dump + quarterly restore drill; WAL/PITR phase 2 if RPO tightens.
Rationale: affordable; verified restore mandatory.
Consequences: RPO <=24h phase1 [A]; RTO <=4h [A].
Risks: untested backup = no recovery; host profile affects automation.
Revisit: site survey (R-11) or RPO requirement <=15min.

## ADR-DB-013 Historical valuation and backdating
Status: Proposed (pending accountant validation).
Context: AVCO/FIFO/specific-id; backdated ops; late invoices; closed periods.
Options: silent recalculation; adjustment-only; prohibit backdating.
Decision: initial AVCO; no silent rewrite; closed-period backdating rejected/reopen audited; open-period
backdating creates adjustment layers + differential journals; FIFO/specific-id deferred.
Rationale: preserves posted history; IAS 2 intent.
Consequences: cost_method policy column reserved; adjustment documents required.
Risks: AVCO recalculation policy [O]; accountant sign-off needed.
Revisit: accountant memo or export costing requirement.

## ADR-DB-014 Roles and privileges
Status: Accepted (refines P0.2 privilege-test intent).
Context: cross-module single txn; module write ownership.
Options: SET ROLE per facade; single app role member of all; per-module runtime roles.
Decision: pyrb_owner (DDL), pyrb_app (member of all module roles), pyrb_report (read-only),
pyrb_mod_<module> NOLOGIN grant-verification roles. No per-call SET ROLE initially.
Rationale: cross-module ACID needs broad runtime DML; app-layer is primary boundary.
Consequences: DB grants alone do NOT enforce module writes at runtime; import-linter/AST/facade tests do.
Risks: local bypass -> CI architecture tests catch before merge.
Revisit: multi-team or stronger DB-enforced isolation requirement.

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
