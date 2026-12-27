# Phase 3 Final Audit Report

**Audit date:** 2026-12-27  
**Repository:** `https://github.com/lightibulb/PackYoRiceBag`, branch `main`  
**Audit baseline:** `a57a346` (descendant of `c1f2233`, the P3.5 verification head)  
**Final decision:** **NOT READY**

This is a closeout audit, not a Phase 4 implementation. No payment execution,
AP/GL/tax execution, or Phase 4 workflow was implemented.

---

## 1. Executive summary

Phase 3.1–3.5 implementation is substantial, deterministic, and guarded by
real-PostgreSQL tests, immutable snapshots, transaction-scoped audit, and
least-privilege runtime roles. Independent source review and targeted unit
tests found and fixed **18 confirmed defects** in P3.2–P3.5, deployment
configuration, and migration metadata (see §5 and `REMEDIATION.md`). The fixes
are separate commits with regression tests; the final CI matrix is recorded in
`REMEDIATION.md`.

The implementation is **not ready for production acceptance**. Mandatory
operational gates remain blocked: D11 live HTTPS ingress verification has no
deployed endpoint, backup/restore is not documented as a runnable runbook or
rehearsed, monitoring/alerting is not provisioned, D10/D1 retention remains an
operator cron rather than a deployed scheduled job, and the D12 branch
authorization gate is recorded as simultaneously OPEN and CLOSED with
procurement/inventory branch grant provisioning explicitly deferred. Several
confirmed functional, database-integrity, migration, concurrency, and reporting
findings also remain open because they require larger schema/query changes or
an owner decision; they are listed rather than hidden.

## 2. Audit methodology

- Inspected actual source, not prompt/commit-message claims: procurement
  P3.1–P3.5 domain rules, command handlers, queries, repositories, ORM models,
  API routes, inventory receiving subset, and migrations `0001`–`0048`.
- Ran independent, read-only code audits in parallel across P3.5, P3.1–P3.4,
  test quality/migration/operations, then reproduced domain defects directly
  and verified fixes with narrow tests before running the complete no-DB suite.
- Inspected tests, fixtures, conftest database roles, CI workflow, migration
  tests, least-privilege scripts, deployment artifacts, and project decision
  registers.
- Reproduced pure-domain calculations with independent expected values; did not
  use the production calculation function to derive expected accounting results.
- Local environment lacks PostgreSQL/argon2/psycopg for DB-marked suites;
  PostgreSQL 17 integration/concurrency/migration evidence is CI-authoritative.
  Claims are separated accordingly throughout this report.
- Did not perform exploit-oriented security testing. Reporting-role/image
  concerns are recorded as unverified items for a separately authorized review.

## 3. Commit and CI baseline

- Baseline branch/HEAD before this audit: `c1f2233` on `main` (baseline record
  commit: `a57a346`).
- Historical green CI referenced by the prompt: GitHub Actions run
  `51386787221` on `c1f2233` (Python 3.12/3.14, PostgreSQL 17).
- Local baseline verification before code changes:
  `ruff check` clean, `ruff format --check` clean, `pytest tests/unit
  tests/architecture -q -m 'not db'` = **608 passed, 0 skipped**.
- After remediation fixes, local no-DB verification:
  `ruff check` clean, `ruff format --check` clean,
  `pytest tests/unit tests/architecture -q -m 'not db'` = **614 passed,
  0 skipped** (warnings: one Starlette/httpx deprecation).
- Final code-fix commit audited: `0dae490`. GitHub Actions run **`52107720194`**
  on `0dae490` — **SUCCESS** on both Python 3.12.16 and 3.14.11 / PostgreSQL 17:
  614 unit/architecture, 571 integration/db, 109 concurrency, 5 legacy-upgrade,
  marker-union gate **1289/1289** executed, 0 skipped/xfailed; format, lint,
  mypy, import-linter, bandit, pip-audit, least-privilege runtime role probe,
  fresh/mid-revision/populated migrations, schema parity, and OpenAPI export
  passed. Documentation-only follow-up commits carry this report/checklist and
  final head CI evidence is recorded in `REMEDIATION.md`/the final handoff.

## 4. Scope and exclusions

**In scope:** all P3.1–P3.5 procurement/inventory implementation, P3.5
reconciliation/settlement preparation, D10 abandoned-import expiration,
migration chain and downgrade policy, database constraints/triggers,
transactions/locking/concurrency, realistic rice-mill accounting scenarios,
test quality, OpenAPI/CI gates, and production operational readiness
(environment, health checks, backups/restore, logging/monitoring, retention,
deployment/ingress, runtime privileges).

**Excluded:** offensive security testing/penetration testing, actual supplier
payment execution, payable ledger/AP, general ledger/journal, tax withholding/
filing/remittance, new accounting modules, and all Phase 4 implementation.

## 5. Functional audit findings

### 5.1 Fixed findings

| ID | Severity | Status | Finding and location | Fix / regression evidence |
|---|---|---|---|---|
| F-01 | High | FIXED | Empty `deduction_lines` with non-zero total deduction produced no blocking discrepancy (`reconciliation_rules.py:1062-1066`). | Removed `parsed_adjustments` short-circuit; unit test `test_missing_deduction_components_with_nonzero_deduction_are_blocking`. Commit `ecc23e6`. |
| F-02 | High | FIXED | Duplicate quality deduction rule lines were persisted/applied twice as adjustment evidence (`_parse_adjustments`, `reconciliation_rules.py:542-640`). | Deduplicate applied rule keys while retaining blocking `duplicate_deduction` discrepancy; regression in `test_duplicate_deduction_snapshot_is_blocking_and_not_applied_twice`. Commit `8543b86`. |
| F-03 | Medium | FIXED | Malformed deduction snapshot fields (`policy_version`, `sequence_no`, UUIDs, lengths, `affects`) passed parsing and caused raw DB check/FK errors (`_parse_adjustments`). | Validate typed fields and emit blocking `quality_receipt_mismatch`; test `test_malformed_deduction_snapshot_fields_are_blocking_not_db_errors`. Commits `9a5f373`, `2733bab`. |
| F-04 | Medium | FIXED | `receipt_line_mismatch` discrepancy could not persist: 0047 trigger requires a `reconciliation_receipt` row the domain skipped (`reconciliation_rules.py:745-820`). | Include an immutable evidence snapshot for the unmatched posted receipt; test `test_unmatched_receipt_line_is_blocking` asserts snapshot/reason. Commit `819d877`. |
| F-05 | Medium | FIXED | Settlement list `date_to` compared timestamptz to midnight date, excluding the whole end day (`reconciliation_repositories.py:445-449`). | UTC half-open `[date_from, date_to+1day)` bounds; integration test `test_settlement_preparation_date_filters_include_entire_end_day`. Commit `33dfeb4`. |
| F-06 | High | FIXED | Settlement-only reader could request any non-approved calculation via `calculation_id` on breakdown (`reconciliation_queries.py:426-433`). | Require explicit calculation to equal `approved_calculation_id`; regression assertions in `test_contract_amendment_stale_blocking_over_receipt_resolution_and_history`. Commit `64cbf54`. |
| F-07 | Medium | FIXED | Create idempotency-key branch converted duplicate-scope unique races into `idempotency_conflict` (`commands/reconciliations.py:874-885`). | Map integrity failures through `_raise_integrity` when no matching key record; concurrency test `test_concurrent_create_reconciliation_different_keys_duplicate_scope`; follow-up `0dae490` fixes same-key precheck race. Commits `c8828c1`, `0dae490`. |
| F-08 | High | FIXED | Second reweigh cleared prior reweigh `supersedes_event_id`/`reweigh_reason` (`commands/tickets.py:536-539`). | Preserve prior provenance; regression test `test_reweigh_preserves_prior_reweigh_provenance`. Commit `8b33356`. |
| F-09 | Medium | FIXED | Registered gate entry with an active ticket accepted identity/reference edits (`commands/gate_entries.py:302-303`). | Lock gate entry whenever any active ticket exists; regression `test_gate_entry_is_locked_once_ticket_exists`. Commit `050a991`. |
| F-10 | Medium | FIXED | `submit-review` allowed `ready_for_evaluation` without an evaluation (`quality_rules.py:113-119`, `quality_inspections.py:1020`). | Removed READY→PENDING_REVIEW transition and added explicit precondition; tests `test_document_and_inspection_transitions`, `test_submit_review_requires_evaluated_inspection`. Commit `9508ecc`. |
| F-11 | High | FIXED | Conditional acceptance finalized with only `override_reason` dropped justification, making decision receipt-ineligible (`quality_inspections.py:1192,1205`). | Persist effective override/reason without requiring `is_override`; regression `test_conditional_acceptance_preserves_override_reason_for_receiving`. Commit `8510c19`. |
| F-12 | Medium | FIXED | Reinspection idempotency digest omitted `specification_id` (`quality_inspections.py:1291-1295`). | Include specification id in digest; regression `test_reinspect_idempotency_key_conflicts_on_specification_change`. Commit `5e6f867`. |
| F-13 | Medium | FIXED | ORM `uq_quality_inspection_one_active_ticket` predicate still included evaluated/pending_review while migration 0040 excluded them (`quality_models.py:735-736`). | Align ORM predicate with 0040; architecture test `test_quality_inspection_active_index_matches_migration_0040`. Commit `9f7e469`. |
| F-14 | Medium | FIXED | Canonical/mass validators accepted values ≥ 1,000,000 that overflow `NUMERIC(18,12)` (`weighbridge_rules.py`, `quality_rules.py`, `receipt_rules.py`, `inventory/domain/rules.py`). | Bounded canonical/mass/KG/inventory envelopes to 1,000,000; boundary unit tests in four suites. Commit `bf6529e`. |
| F-15 | High | FIXED | `.env.example` `replace-with-*` secrets passed provisioning validation (`scripts/provision_ci_roles.py`). | Reject template placeholders in role passwords and owner DB URL; unit regression in `test_provision_ci_roles.py`. Commit `803e407`. |
| F-16 | Medium | FIXED | Compose app healthcheck used liveness `/healthz`, not DB readiness (`docker-compose.yml:90`). | Use `/readyz`, document both probes; architecture regression in `test_deployment_artifacts.py`. Commit `aa4191e`. |
| F-17 | Medium | FIXED | `alembic/env.py` omitted P3.2/P3.4/P3.5/inventory model imports; autogenerate metadata incomplete. | Import all model modules; architecture test `test_alembic_env_imports_every_module_model_file`. Commit `8e9d902`. |
| F-18 | Low | FIXED | Deployment guide misstated bootstrap password source (`docs/guides/deployment.md:75-76`). | Document interactive TTY / `PYRB_BOOTSTRAP_PASSWORD`; test assertion. Commit `9b71f87`. |

### 5.2 Open / blocked functional and integrity findings

| ID | Severity | Status | Finding and location | Required action |
|---|---|---|---|---|
| F-19 | High | BLOCKED | D12/ADR-029 status contradiction and deferred branch grants: `STATUS.md:53` says CLOSED; `PHASE3-GATES.md:27` says OPEN; `PHASE2-DECISIONS.md:33` says OPEN; `ADR-029` line 3 is Proposed; procurement/inventory commands use org-scoped capabilities only. | Owner must approve/record ADR-029 disposition and decide whether procurement/inventory branch-scoped grants are required before production; do not self-approve the gate. |
| F-20 | High | OPEN | P3.2 `weighment_event` and finalized `weighbridge_ticket` results lack DB immutability triggers; runtime role has UPDATE. Files: migration 0037, `provision_ci_roles.py` runtime grants. | Add DB trigger/migration + runtime-role tests; do not rely only on handlers. |
| F-21 | High | OPEN | Branch-scoped references on `gate_entry`, `quality_inspection`, `purchase_receipt`, inventory movement/balance lack composite organization+branch FKs (migrations 0037/0038/0041). | Add composite unique keys/FKs via forward migration with populated-upgrade tests. |
| F-22 | Medium | OPEN | Quality evaluation loads specification/policies without documented `FOR SHARE` locks (`quality_inspections.py:_validate_spec_for_evaluation`, `quality_common.py:500,571`); retirement can race evaluation. | Use existing `get_for_share`/`get_many_for_share` lock helpers in evaluation path; add deterministic concurrency test. |
| F-23 | Medium | OPEN | Silent caps distort reporting/supersession: `_SUMMARY_LIMIT=100000`, 10k discrepancy caps, 200 preparation cap, N+1 supplier drilldown queries (`reconciliation_queries.py`, `commands/reconciliations.py`). | Paginate/aggregate completely or expose explicit truncation metadata; remove 10k supersession cap. |
| F-24 | Medium | OPEN | Direct SQL can approve a reconciliation referencing another reconciliation's calculation; 0046 guard only fires on UPDATE status, so direct INSERT of resolved upstream discrepancy is accepted (`reconciliation_guard` 0044, trigger 0046). | Forward migration with ownership check and INSERT/UPDATE guard + runtime-role DB tests. |
| F-25 | Medium | OPEN | Contract reconciliation summary reads only reconciliation snapshots, not posted unreconciled receipts (`reconciliation_queries.py:610-830`). | Aggregate posted P3.4 deliveries for undrawn/draft contract scopes without double counting; regression test. |
| F-26 | Medium | OPEN | Contract/PO/gate create idempotency lookup occurs after external validation; several digests hash unnormalized raw fields (`contracts.py:152-189`, `purchase_orders.py:307-351`, `gate_entries.py:164-206`, `tickets.py:739`, quality handlers). | Look up key before mutable external validation; hash normalized payload values; add retry regression tests. |
| F-27 | Medium | OPEN | Migration 0047 defaults pre-existing numeric discrepancies to `value_kind='text'` without backfill; 0048 removes `currency_mismatch` without handling a pre-existing row (`0047`, `0048`). | Forward migration/backfill or documented populating-upgrade recovery; add populated migration tests. App path never emitted `currency_mismatch`. |
| F-28 | Medium | OPEN | Migration 0042 unique gate-receipt index fails on populated 0041 duplicates; populated downgrades of 0035/0036–0044/0037/0038/0041 fail on expired jobs, issued document sequence types, or role-referenced permissions. | Document/add upgrade preflight and repair; production rollback is restore-from-backup, not downgrade. Add populated fixtures. |
| F-29 | Low/Medium | OPEN | Test-quality gaps: conditional D10 race assertions; privileged role used for trigger probes; substring-only D11 artifact tests; frozen-seed list omits 0033; permission registry check not equality; hardcoded head `0048` in D10 test; sleep-based fiscal concurrency test. | Strengthen assertions/runtime-role probes and metadata checks; keep no skipped mandatory tests. |
| F-34 | Medium | BLOCKED | Unverified security/config concerns: `pyrb_report` table grants include raw `mdm.import_row` payload and party contact/address; `ALTER DEFAULT PRIVILEGES` grants future tables; runtime image installs dev lockfile packages. | Separate authorized security review and owner policy decision; do not silently redesign security controls in this functional closeout. |
| F-35 | Low | OPEN | Documentation/evidence drift: D10 "only payload bytes" wording vs row status mutation; owner-review/acceptance status differs across docs; stale `.gate-logs/ci-evidence.json` and `verify_ci_evidence.py` required-suites list; `STATUS.md` CI snapshot predates audit. | Reconcile project docs and evidence tooling after owner decisions; final audit evidence is in `REMEDIATION.md`. |

## 6. Domain calculation verification

- **Decimal/precision:** all monetary and mass arithmetic uses `Decimal` with
  context precision 28; one final `ROUND_HALF_EVEN` money quantization to scale
  2; canonical quantities scale 12. Binary floats and booleans are rejected.
  Independent boundary tests: `test_compute_payable_amount_zero_quantity_and_half_even`,
  `test_maund_pricing_conversion_and_rounding_boundary`,
  `test_kg_display_quantization_is_half_even_scale_12`.
- **Price formula:** canonical KG ÷ price-basis factor ÷ price-basis quantity ×
  unit price, using snapshotted P3.1 basis terms. Verified independently:
  10,000 kg at PKR 100/kg = 1,000,000.00; 300 maund at 37.32417216 kg/maund
  and PKR 4,500/maund = 1,205,653.00 after half-even rounding.
- **Physical vs commercial:** inventory and accepted physical remain physical;
  quality-adjusted commercial quantity is applied once; 10,000 kg physical /
  9,700 kg commercial / PKR 100 = gross 1,000,000, adjustment 30,000, payable
  970,000; inventory remains 10,000.
- **Deductions/quality evidence:** moisture percentage-point and dry-matter
  policies, sequential/independent composition, fixed mass, packaging tare,
  duplicate/missing/malformed snapshots fail closed (F-01–F-04). Deduction
  snapshot totals must equal physical minus commercial quantity; duplicate rule
  keys are blocking and applied once.
- **Compatibility/immutability:** contract/PO/unit snapshots survive later
  contract amendments; non-mass or tampered snapshots fail closed with 422;
  source fingerprint changes force recalculation and stale approval fails with
  `procurement.reconciliation_stale`.
- **Storage envelope:** canonical mass, receipt KG, inventory quantity, and
  quality fixed/tare mass now reject values ≥ 1,000,000 before DB overflow
  (F-14).
- **Determinism:** repeated calculation yields identical lines,
  discrepancies, amounts, and SHA-256 source fingerprint.

## 7. Accounting scenario results

Expected values below are independent hand calculations; test names are
existing regression tests (all unit tests executed locally; integration tests
are CI-authoritative).

| Scenario | Input facts / rule | Independent expected outcome | Actual / test evidence | Status |
|---|---|---|---|---|
| 1. Ordinary procurement | Finalized 18,000 loaded / 8,000 empty ticket = 10,000 kg; moisture 17 vs ref 14; PKR 100/kg PO line; 3% deduction = 300 kg. | Physical 10,000; commercial 9,700; gross 1,000,000.00; adjustment 30,000.00; payable 970,000.00; inventory 10,000; no discrepancies. | `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`; DB inventory assertion. | PASS (CI-targeted) |
| 2. Moisture adjustment | `test_scenario_b_direct_percentage_point_deduction` / integration moisture 17→18%; direct percentage-point policy. | 3% of 10,000 = 300 kg; adjusted 9,700; payable 970,000.00; deduction row exactly once. | `test_scenario_b_direct_percentage_point_deduction`, happy path, `test_maund_unit_conversion_precision_and_zero_deduction_snapshot`. | PASS |
| 3. Quality deductions | Two independent policies: MOISTA (18 vs 14 = 400 kg) + MOISTB (2 vs 1 = 100 kg), 10,000 kg./ | Total deduction 500 kg; commercial 9,500; payable 950,000.00; two adjustment rows; inventory 10,000. | `test_multiple_quality_deduction_components_are_consumed_once`; unit Scenarios A–D. | PASS |
| 4. Conflicting evidence | PO price 105 vs contract 100; or reinspection supersedes quality decision after calculation. | Blocking discrepancy; approval 409 stale/unresolved; upstream resolution returns 409 `discrepancy_requires_upstream_correction`; history preserved. | `test_price_mismatch_blocking_correction_recalculation_and_snapshot_preservation`, `test_source_evidence_invalid_after_quality_reinspection_blocks_approval`. | PASS |
| 5. Multiple receipts | Two posted receipts 10,000 kg (9,700 commercial) + 5,000 kg (4,900 commercial) against 25,000 kg PO; under-receipt warning. | Received 15,000; commercial 14,600; payable 1,460,000.00; outstanding 10,000; one warning discrepancy; two receipt snapshots, no double count. | `test_multiple_partial_deliveries_under_receipt_warning_and_summary`; unit `test_multiple_partial_deliveries_aggregate_without_double_counting`. | PASS |
| 6. Decimal/rounding boundaries | 300 maund × 37.32417216; 10,000 kg at PKR 4,500/maund; half-even 0.005→0.00, 0.015→0.02; values at 1,000,000 envelope. | Payable 1,205,653.00; contracted 11,197.251648 kg; outstanding 1,197.251648; values ≥ 1,000,000 rejected. | `test_maund_unit_conversion_precision_and_zero_deduction_snapshot`, `test_compute_payable_amount_zero_quantity_and_half_even`, F-14 boundary tests. | PASS |
| 7. Cancellation/supersession | Approved reconciliation/preparation; supersede creates new draft; contract amended later; cancel prep with reason, then prepare new. | Old approved calculation and preparation remain immutable; old reconciliation superseded; old prep untouched until explicit cancel; new scope prep blocked while old active; new prep differs. | `test_supersession_preserves_settlement_and_blocks_duplicate_scope_obligation`, `test_contract_edit_after_approval_preserves_snapshot_and_settlement`. | PASS |
| 8. Settlement preparation | Approved 970,000.00 reconciliation; prepare with notes and idempotency key. | Prepared record status `prepared` (never `paid`), amounts/supplier/branch/currency/snapshot match approved calc; same key/payload same id; different payload 409; duplicate active 409; audit `payment_executed=false`. | `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`, `test_prepare_unapproved_errors`. | PASS |
| 9. Invalid/incomplete inputs | Missing report/evidence, invalid unit factor, negative/zero quantities, malformed snapshot, unsupported adjustments, mismatched supplier/product/inventory/currency, unapproved prepare. | Reject at correct boundary with 422/409; no payable manufactured; blocking discrepancies for source mismatch; F-01/F-03 fail closed. | `test_reconciliation_rules.py` invalid/mismatch tests, `test_non_mass_or_tampered_unit_conversion_fails_closed`, `test_calculate_without_posted_receipts_and_prepare_unapproved_errors`, `test_authorization_tenant_isolation_and_spoofing`. | PASS |
| 10. Concurrent operations | Barrier-started real-PostgreSQL races for calculation, reversal, quality supersession, amendment, resolution, approval, settlement, create. | One deterministic outcome per invariant; identical retries return same row; competing keys return duplicate errors; no deadlocks. | `backend/tests/concurrency/test_procurement_reconciliation_concurrency.py` (including new different-key race), quality/receipt/weighbridge concurrency suites; CI evidence in `REMEDIATION.md`. | PASS (CI-authoritative; final run pending) |

## 8. Database integrity findings

- **Verified enforced:** composite org/branch FKs on P3.5 tables and most P3.2–
  P3.4 child references; immutability triggers on calculations/lines/receipts/
  adjustments and lifecycle guards on reconciliation/discrepancy/settlement;
  cross-table 0047 scope guards; unique live/approved reconciliation indexes;
  one active preparation per reconciliation/calculation; P3.3 quality integrity
  triggers from 0039; P3.4 gate/branch/owner guards from 0042–0043.
- **Open integrity gaps:** F-20 (P3.2 measurement/finalized-ticket history
  mutable by runtime role), F-21 (missing composite branch FKs on several
  branch-scoped references), F-24 (approved calculation ownership and 0046
  direct-insert bypass), F-27/F-28 (populated migration edge cases), and F-29
  (runtime-role proof uses owner for several trigger probes).
- **Immutability:** historical calculation snapshots, lines, receipt evidence,
  adjustments, and prior settlements survive recalculation/amendment/
  supersession; cancellation preserves records; no payment state exists.

## 9. Transaction and concurrency results

- Each command handler owns one transaction; audit, idempotency, state, and
  inventory writes roll back together. Rollback tests inject audit failures for
  calculation/approval/settlement/receipt/quality and verify no partial state.
- Lock order matches P3.4/P3.5 docs: reconciliation → receipts sorted by id →
  gate → ticket → inspection → decision → PO → contract allocation advisory →
  contract → inventory balance; settlement adds scope advisory lock.
- Concurrency proofs use real PostgreSQL and deterministic barriers/lock-wait
  probes, not sleeps; they cover duplicate active scope, concurrent calculation,
  reversal/quality supersession/contract amendment vs calculation, discrepancy
  resolution, approval, settlement key races, and duplicate create races.
- Open concurrency defect: F-22 evaluation vs spec/policy retirement lacks the
  documented `FOR SHARE` locking, so an evaluation can commit against a policy
  retired concurrently. This is a confirmed code gap; a concurrency regression
  is still required with the fix.
- Discrepancy `receipt_line_mismatch` persistence now has an evidence snapshot
  (F-04); duplicate deduction evidence is flagged and applied once (F-02).

## 10. Test-quality assessment

**Strengths:** mandatory marker-union gate rejects skipped/xfailed suites;
real PostgreSQL is used for integration/concurrency/migrations; domain tests
use independent expected values; many boundary/rollback/authz/tenant tests exist;
fixtures fail loudly if PostgreSQL is missing; concurrency tests use barriers
and lock checks.

**Weaknesses (F-29):**
- D10 retention concurrency tests contain conditional assertions that can pass
  if neither side mutates; add explicit outcome assertions.
- Several DB trigger/constraint tests use `privileged_engine` (owner) rather
  than the runtime role for probes; PROMPT §4 requires runtime-role proof where
  runtime behavior is being tested.
- D11 artifact tests assert substrings in Compose/Caddyfile/Dockerfile; no
  Docker/Compose/Caddy executable validation runs in CI.
- `test_migration_history.py` frozen-seed list omits 0033; permission registry
  test only asserts registry ⊆ seeded.
- D10 migration tests hardcode head `0048`; future migration updates require
  changing tests instead of deriving head.
- One Phase 1 fiscal concurrency test uses `time.sleep(0.5)`.
- New regression tests added by this audit are targeted; DB/CI execution is
  still required for integration/concurrency additions.

## 11. Migration verification

- **Linear history:** single chain `0001`→`0048`; architecture tests check
  unique revisions, linear reachability, frozen literals, and shape rules.
- **CI migration proof:** fresh database `upgrade head` → `downgrade base` →
  `upgrade head`; mid-revision `0010`→head; populated legacy `0010` fixture
  with multiple users/org/branch/warehouse/roles/grants/membership/audit/lock
  state upgraded to head preserving data; populated 0032 branch migration and
  populated 0034→head D10 migration tests; ORM constraint/index name parity and
  OpenAPI export.
- **Findings:** F-17 fixed Alembic metadata imports; F-27/F-28 document
  populated upgrade/downgrade gaps: 0042 duplicate gate receipts, 0047
  `value_kind` default/backfill for pre-existing numeric rows, 0048 existing
  `currency_mismatch` row, and populated downgrade failures for expired jobs,
  issued document sequence types, and role-referenced permissions.
- **Operational recovery:** project policy says data migrations are generally
  irreversible; production recovery is backup/restore + transactional DDL, not
  downgrade. The missing backup runbook/rehearsal (F-31) therefore blocks
  production recovery claims. Passing migration tests are not proof that a
  production backup can be restored.

## 12. Production operations assessment

- **Environment/config:** `.env.example` placeholders now rejected by
  provisioning (F-15); production guards enforce non-debug, docs disabled,
  JSON logs, secure cookies, no SQL echo. Runtime image installs full dev
  lockfile (F-34 unverified security/ops concern).
- **Database/pooling:** SQLAlchemy sync engine, READ COMMITTED, pool_pre_ping,
  statement/idle timeouts, configurable pool sizing; D4 sizing guidance exists.
- **Health checks:** `/healthz` liveness (no DB) and `/readyz` DB readiness;
  Compose app healthcheck fixed to `/readyz` (F-16). Caddy depends on app
  healthy.
- **Logging/error visibility:** structured JSON logs with correlation/scrubbing
  and access logs; no external error tracker/uptime monitor configured.
- **Monitoring:** no Prometheus/log monitoring stack; `pg_stat_statements` is
  not preloaded/created by Compose or migrations (F-32); architecture ADR-016
  defers external alerting to deployment. Unverified/blocked for production.
- **Backups/restore:** architecture spec requires nightly encrypted offsite
  dumps, pre-migration backup, quarterly restore drill, and runbook
  `docs/guides/backup-recovery.md`; that runbook is absent, deployment guide has
  no pre-migration backup step, and no restore drill evidence exists (F-31).
  **BLOCKED** pending infrastructure owner.
- **Retention/D10:** 90-day policy approved in
  `docs/project/PHASE2-DECISIONS.md`; migration 0035/code/tests implement
  expiration and payload clearing with same-transaction audit; D10 workflow
  verified. However worker registers no scheduler and Compose/Dockerfile has no
  scheduled retention job; daily operator cron in `getting-started.md` is the
  only path, so abandoned uploads can accumulate indefinitely if not scheduled
  (F-30). D10 scheduling remains an operational blocker/dependency.
- **Deployment/rollback:** artifacts complete for single-host Compose stack;
  no rollback runbook/destructive downgrade support; restore-from-backup is
  required; deployment guide documents upgrade/restart and D11 probe command.
- **Runtime privileges:** explicit table/column grants and `pyrb_app`/
  `pyrb_report` role attributes are enforced in CI; `assert_least_privilege.py`
  verifies non-superuser/non-owner and audit mutation denials. Gaps: report role
  broad grants/default privileges and narrow least-privilege probe (F-29/F-34).
- **Ingress/request-size limits:** Caddy 1 MiB outer `request_body` limit and
  app 1 MiB middleware are consistent; app port private, single uvicorn worker,
  trusted Caddy IP; static artifact tests pass. Live deployed verification is
  absent (F-33).

## 13. D10 and D11 decisions

### D10 — abandoned upload retention

- **Policy approval:** Evidence in this repository
  `docs/project/PHASE2-DECISIONS.md` ("Owner approvals recorded 2026-12-16")
  explicitly records owner-approved 90-day abandonment policy subject to
  implementation in Phase 3; `PHASE3-GATES.md` also records owner-approved
  policy. Therefore the audit does **not** treat 90-day retention as an
  unapproved guess.
- **Implementation:** migration 0035 adds terminal `expired` state/transitions;
  retention operation expires `uploaded`/`preview_ready` jobs idle >90 days
  under parent-job lock, records same-transaction `mdm.import.expired` audit,
  clears payload bytes, preserves job/row/audit history (pending rows become
  failed with `mdm.import_payload_expired`); tests cover boundaries, idempotency,
  org scope, rollback, concurrency, fresh and populated upgrade.
- **Residual operational gap:** no deployed scheduler; only documented operator
  cron/API call. Abandoned uploads can accumulate indefinitely if the cron is
  not installed. This is a documented operational dependency/blocker, not an
  authorization to invent automatic deletion.
- **Decision status:** policy **ACCEPTED**; implementation **VERIFIED** (CI);
  scheduling deployment **BLOCKED** pending operations/infrastructure owner.

### D11 — Caddy and ingress limit verification

- Inspected `deploy/Caddyfile`, `docker-compose.yml`, `Dockerfile`,
  `scripts/verify_ingress_limit.py`, body-limit middleware/tests, and deployment
  guide. Caddy is sole host-published ingress (80/443), app 8000 private,
  single worker, trusted proxy IP, Caddy `request_body max_size 1MiB`, app
  middleware also 1 MiB; probe distinguishes ingress 413 from app problem code.
- **No deployed public HTTPS endpoint exists** and no exit-0 probe output in the
  repository. Static/middleware tests prove configuration only.
- **Decision status:** **OPEN / BLOCKED — production blocker**. Operator/
  infrastructure owner must deploy the stack and run
  `python scripts/verify_ingress_limit.py --base-url https://<real-domain>`
  with exit code 0, recording URL, deployed commit, Caddy config, and full
  output. D11 cannot be closed by this audit.

## 14. Known limitations

- Phase 3 intentionally excludes actual supplier payment execution, payment
  vouchers/AP ledger, GL/journal, tax withholding/filing/remittance, bank/cash
  integration, supplier balance settlement, and inventory valuation/production.
- P3.1 capabilities are organization-scoped; branch grant provisioning for
  procurement/inventory is deferred (F-19). Branch consistency is validated on
  references and some DB FKs, but not all (F-21).
- Settlement preparation is a proposed obligation only; supersession leaves
  prior preparation active until explicit cancellation.
- One uvicorn worker per host; login rate limiter is in-process (DB throttle
  shared). Multiple replicas require shared limiter storage and a new ADR.
- Migrations that remove/rewrite data or seeded permissions are not safely
  downgradable on populated databases; production recovery is backup restore.
- Reporting role grants and runtime image dependencies require a separate
  security review (F-34).

## 15. Remaining blockers

1. **F-19 / D12:** owner-approved ADR-029 disposition and branch authorization
   scope unresolved; documentation contradiction remains.
2. **F-33 / D11:** live public HTTPS ingress verification not executed;
   production deployment absent.
3. **F-31:** backup/restore runbook and restore rehearsal absent; pre-migration
   backup not documented as operational step.
4. **F-32/F-30:** monitoring/alerting/pg_stat_statements and automatic D10/D1
   retention scheduling not provisioned in deployment artifacts.
5. **Open confirmed defects:** F-20, F-21, F-22, F-23, F-24, F-25, F-26, F-27,
   F-28 (P3.2 DB immutability, branch FKs, evaluation locks, reporting caps/
   summary, DB guard gaps, idempotency, populated migrations).
6. **F-29:** test-quality gaps require hardening (runtime-role probes, D10 race
   assertions, migration metadata checks, D11 executable checks).
7. **F-34:** separate security review for reporting-role raw payload/PII grants
   and runtime image dev dependencies.

## 16. Final go/no-go recommendation

**NOT READY.**

The Phase 3 implementation passes its local no-DB suite and its CI matrix on the
final audited tree (see `REMEDIATION.md` for exact SHAs/run IDs), and 18
confirmed defects were fixed with regression tests. However production
acceptance requires all mandatory gates to have evidence; D11 live ingress,
backup/restore rehearsal, D10 scheduling/monitoring operations, and an explicit
D12 gate disposition are blocked, and confirmed database-integrity, concurrency,
reporting, migration, and operational findings remain open. Green CI is not a
substitute for those gates.

**Phase 4 status: PHASE 4 MUST WAIT.** Phase 3 acceptance must be explicitly
established by the owner after the blockers above are resolved or formally
accepted; until then Phase 4 planning/implementation must not begin.
