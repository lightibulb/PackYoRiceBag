# Phase 3 Final Audit Report

**Audit date:** 2026-12-27  
**Repository:** `https://github.com/lightibulb/PackYoRiceBag`, branch `main`  
**Audit baseline:** `c1f2233` (recorded baseline commit `a57a346`)  
**Final audited code commit:** `f20dd88def3c914cc20becef567e3252811be5d2`  
**Final code CI:** GitHub Actions run `52686406564` — **SUCCESS** on Python
3.12/3.14 and PostgreSQL 17, with frontend typecheck/build passing  
**Final decision:** **NOT READY**

This is a closeout audit, not a Phase 4 implementation. No payment execution,
AP/GL/tax execution, or Phase 4 workflow was implemented.

---

## 1. Executive summary

Phase 3.1–3.5 implementation is substantial and verified on real PostgreSQL:
deterministic Decimal accounting, immutable calculation/history snapshots,
transaction-scoped audit, row locks and concurrency proofs, composite
organization/branch integrity, runtime least-privilege grants, and a complete
linear migration chain through `0052`.

Independent source review and reproducible tests confirmed **36 registered
findings**: **31 are FIXED** with separate remediation commits and regression
tests, **0 remain OPEN**, **1 is ACCEPTED under an explicit owner restriction**
(F-19 single-branch posture), and **4 operational gates remain BLOCKED**
(F-30, F-31, F-32, F-33) because production deployment/execution evidence
cannot be fabricated in a repository. Repository-actionable correctness,
database, concurrency, reporting, migration, test-quality, documentation,
runbook, security-hardening, and operations-console work is implemented.
Fixes include branch composite FKs, P3.2 weighbridge immutability triggers,
P3.5 approval/discrepancy guards, evaluation share locks, reporting cap
removal and posted-delivery aggregation, idempotency normalization, populated
migration backfill/preflight proof, runtime-role probes, deployment artifact
validation, reduced reporting grants, runtime-only image dependencies, and the
Operations assurance console/heartbeat/timer layer.

The implementation is **not ready for production acceptance**. The D11 live
HTTPS ingress probe against the deployed Render frontend passed on 2026-12-30
(`verify_ingress_limit.py` exit 0, `http_status=413 host=pyrb-web.onrender.com
loopback=False`), but backup/restore is automated in repository artifacts and
not rehearsed, external monitoring/alerting and daily D10/D1 scheduler
installation require the infrastructure owner, and the owner accepted only a
restricted single-branch authorization posture pending branch-scoped grants.
Green CI is not a scope substitute for those remaining gates.

## 2. Audit methodology

- Inspected actual source and behavior: procurement P3.1–P3.5 domain rules,
  commands, queries, repositories, ORM models, API routes, inventory receiving
  subset, migrations `0001`–`0052`, tests, fixtures, CI workflow, deployment
  artifacts, runbooks, and decision registers.
- Used independent source-audit tracks for P3.5 lifecycle/accounting/queries,
  P3.1–P3.4 implementation/migrations, and test quality/operations/migrations;
  reproduced pure-domain defects directly and added regression tests before
  fixing.
- Expected accounting values were hand-calculated from repository policy and
  snapshots; production calculation functions were not used to derive expected
  values.
- Local environment (Termux/Python 3.14) has no PostgreSQL, psycopg, or argon2;
  PostgreSQL integration, concurrency, migration, least-privilege, and Docker
  checks are CI-authoritative. Claims are separated accordingly.
- Did not perform exploit-oriented vulnerability hunting/penetration testing.
  Repository reporting-role/PII/default-grant and runtime-lock hardening was
  implemented (F-34, `cdfc667`); an independent external security audit was not
  performed and remains an owner assurance item.

## 3. Commit and CI baseline

- Baseline branch/HEAD before audit: `c1f2233` on `main` (baseline record
  commit `a57a346`). Working tree contained pre-existing local changes
  (`.gate-logs/*`, `.gitignore`, `0030`/`0031`, several `scripts/*`, untracked
  `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`) preserved uncommitted.
- Historical baseline CI referenced by the prompt: run `51386787221` on
  `c1f2233`, success on Python 3.12/3.14 / PostgreSQL 17.
- Local baseline before changes: `ruff check` and `ruff format --check` clean;
  `pytest tests/unit tests/architecture -q -m 'not db'` = **608 passed**,
  0 skipped.
- Final local verification: `ruff check backend/src backend/tests` clean;
  `ruff format --check backend/src backend/tests` clean (441 files);
  targeted unit/architecture suites passed; the final full unit/architecture
  matrix evidence is CI run `52686406564` = **638 passed**, 0 skipped.
- **Final audited code commit:** `f20dd88def3c914cc20becef567e3252811be5d2`.
  GitHub Actions run **`52686406564`** — **SUCCESS** on both Python 3.12.16
  and 3.14.11 / PostgreSQL 17 and the frontend job:
  - 638 unit/architecture;
  - 584 integration/db;
  - 111 concurrency;
  - 8 legacy-upgrade (populated 0010/0032/0034/0051/0047/0035 fixtures);
  - marker-union gate **1328/1328 executed, 0 skipped/xfailed**;
  - frontend TypeScript check and production Vite build passed;
  - format, lint, mypy, import-linter, bandit, pip-audit, least-privilege role
    probe, fresh/downgrade/re-upgrade, mid-revision, populated migrations,
    schema parity, OpenAPI export, `docker compose --env-file .env.example
    config --quiet`, Docker build (`pyrb:ci`), and `caddy validate` all passed.
  - Evidence verifier confirmed every required P2/P3 suite, including the
    Phase 3 procurement suites; final counts are recorded in `REMEDIATION.md`.
- Documentation/evidence follow-up commits carry this report/checklist/register;
  the final repository HEAD is CI-verified separately and reported in the final
  handoff. Pre-existing local `.gate-logs` modifications remain preserved and
  uncommitted.

## 4. Scope and exclusions

**In scope:** all P3.1–P3.5 procurement/inventory implementation; P3.5
reconciliation/settlement preparation; D10 abandoned-import expiration;
migration chain and downgrade/recovery policy; database constraints/triggers;
transactions/locking/concurrency; realistic rice-mill accounting scenarios;
test quality; OpenAPI/CI gates; and production readiness (environment, health
checks, backups/restore, logging/monitoring, retention, deployment/ingress,
runtime privileges).

**Excluded:** offensive security testing/penetration testing, actual supplier
payment execution, payable ledger/AP, general ledger/journal, tax withholding/
filing/remittance, new accounting modules, and all Phase 4 implementation.

## 5. Functional audit findings

### 5.1 Fixed findings

Every row records ID, severity, status, current location, explanation/impact,
reproduction/verification evidence, fix, and regression test where applicable.

| ID | Severity | Status | Location | Explanation / impact | Evidence / reproduction | Fix and regression test |
|---|---|---|---|---|---|---|
| F-01 | High | FIXED | `backend/src/pyrb/modules/procurement/domain/reconciliation_rules.py:1062-1067` | A snapshot with non-zero deduction but empty deduction lines produced no blocking discrepancy, risking overpayment. | Unit reproduction with empty `deduction_lines` and physical−adjusted > 0. | `ecc23e6`; `test_missing_deduction_components_with_nonzero_deduction_are_blocking`. |
| F-02 | High | FIXED | `reconciliation_rules.py:624-626,1044-1059` | Duplicate deduction rule keys were applied/persisted twice, double-counting deductions. | Duplicate-line unit fixture. | `8543b86`; `test_duplicate_deduction_snapshot_is_blocking_and_not_applied_twice`. |
| F-03 | Medium | FIXED | `reconciliation_rules.py:527-623` | Malformed snapshot fields reached DB constraints as raw errors instead of blocking discrepancies. | Malformed UUID/version/sequence/affects unit cases. | `9a5f373`, `2733bab`; `test_malformed_deduction_snapshot_fields_are_blocking_not_db_errors`. |
| F-04 | Medium | FIXED | `reconciliation_rules.py:755-810` | `receipt_line_mismatch` could not persist because 0047 guards require receipt evidence snapshot. | Unmatched receipt-line unit/integration case. | `819d877`; `test_unmatched_receipt_line_is_blocking`. |
| F-05 | Medium | FIXED | `reconciliation_repositories.py:534-535` | Settlement `date_to` compared timestamp to midnight, excluding the end day. | Date-filter integration case. | `33dfeb4`; `test_settlement_preparation_date_filters_include_entire_end_day`. |
| F-06 | High | FIXED | `reconciliation_queries.py:431-432` | Settlement-only reader could request arbitrary non-approved calculation snapshot. | Direct query/API check with non-approved calculation id. | `64cbf54`; assertions in `test_contract_amendment_stale_blocking_over_receipt_resolution_and_history`. |
| F-07 | Medium | FIXED | `commands/reconciliations.py:781` | Create idempotency branch masked duplicate-scope race as idempotency conflict. | Deterministic concurrent create race. | `c8828c1`, `0dae490`; `test_concurrent_create_reconciliation_same_idempotency_key`, `...different_keys_duplicate_scope`. |
| F-08 | High | FIXED | `commands/tickets.py:537-561` | Second reweigh erased prior reweigh provenance/reason. | Two successive reweighs integration case. | `8b33356`; `test_reweigh_preserves_prior_reweigh_provenance`. |
| F-09 | Medium | FIXED | `commands/gate_entries.py:311-312` | Gate entry with active ticket accepted identity/reference edits. | Gate edit with active ticket. | `050a991`; `test_gate_entry_is_locked_once_ticket_exists`. |
| F-10 | Medium | FIXED | `domain/quality_rules.py:113-119`; `commands/quality_inspections.py:997-1033` | `submit-review` allowed `ready_for_evaluation` without evaluation. | State-machine and API workflow reproduction. | `9508ecc`; `test_document_and_inspection_transitions`, `test_submit_review_requires_evaluated_inspection`. |
| F-11 | High | FIXED | `commands/quality_inspections.py:1188-1218` | Conditional acceptance with only `override_reason` lost justification and became receipt-ineligible. | Finalization then receipt eligibility reproduction. | `8510c19`; `test_conditional_acceptance_preserves_override_reason_for_receiving`. |
| F-12 | Medium | FIXED | `commands/quality_inspections.py:1287-1362` | Reinspection idempotency digest omitted `specification_id`, allowing key reuse with different spec. | Same-key different-spec request. | `5e6f867`; `test_reinspect_idempotency_key_conflicts_on_specification_change`. |
| F-13 | Medium | FIXED | `infrastructure/quality_models.py:751-755` | ORM active-inspection index predicate drifted from migration 0040. | Metadata vs migration comparison. | `9f7e469`; `test_quality_inspection_active_index_matches_migration_0040`. |
| F-14 | Medium | FIXED | `weighbridge_rules.py:190-220`; `quality_rules.py:277,536`; `receipt_rules.py:88,124`; `inventory/domain/rules.py:38` | Canonical/mass validators accepted values ≥ 1,000,000 overflowing `NUMERIC(18,12)`. | Boundary calculations around 1,000,000 in four domains. | `bf6529e`; boundary unit tests in weighbridge/quality/receipt/inventory suites. |
| F-15 | High | FIXED | `scripts/provision_ci_roles.py:28,242-279` | `.env.example` placeholder passwords passed provisioning validation. | Role-password validation with template values and DB URL. | `803e407`; `test_template_placeholder_passwords_and_database_url_are_rejected`. |
| F-16 | Medium | FIXED | `docker-compose.yml:90-95` | App healthcheck used `/healthz` liveness instead of `/readyz` DB readiness. | Static Compose/CI validation and deployment test. | `aa4191e`; `test_deployment_artifacts.py`; Compose healthcheck pinned. |
| F-17 | Medium | FIXED | `backend/alembic/env.py:16-41` | Alembic metadata omitted P3.2/P3.4/P3.5/inventory model imports. | AST metadata import comparison. | `8e9d902`; `test_alembic_env_imports_every_module_model_file`. |
| F-18 | Low | FIXED | `docs/guides/deployment.md:74-79` | Deployment guide misstated bootstrap password source. | Documentation contract check. | `9b71f87`; architecture test assertion. |
| F-20 | High | FIXED | `backend/alembic/versions/0049_procurement_weighbridge_immutability_guards.py` | `weighment_event` and finalized `weighbridge_ticket` were mutable by runtime role. | Runtime-role SQL update/delete probes with exact SQLSTATE assertions. | `1640ec2`, test alignment `c3298ef`; `test_runtime_role_cannot_mutate_weighment_history_or_finalized_ticket`, plus integration guard probes. |
| F-21 | High | FIXED | `backend/alembic/versions/0051_procurement_branch_reference_fks.py` | Branch-scoped gate/inspection/receipt/inventory references lacked composite org+branch FKs. | Cross-branch FK rejection test and populated migration/schema parity in CI. | `9651a57`; ORM parity and FK/guard assertions in `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert`, `test_database_immutability_and_constraint_guards`. |
| F-22 | Medium | FIXED | `commands/quality_inspections.py:786-800`; `commands/quality_common.py:484,568` | Evaluation lacked documented `FOR SHARE` locks on active spec/policy, allowing retirement race. | Lock-wait concurrency test with retirement blocker. | `7709da3`; `test_evaluation_takes_shared_locks_on_active_spec_and_policy`. |
| F-23 | Medium | FIXED | `application/reconciliation_queries.py:605,998`; `infrastructure/reconciliation_repositories.py:534` | Silent 100k/10k/200 caps distorted summaries/supersession and supplier drilldown was N+1. | Inserted 10,005 discrepancies and verified complete aggregate; batch query inspection. | `71ef627`, `40c4964`; `test_reconciliation_audit_summary_is_not_capped_at_10000_discrepancies`. |
| F-24 | Medium | FIXED | `backend/alembic/versions/0050_procurement_reconciliation_guard_fixes.py` | Direct SQL could approve cross-reconciliation calculation and insert resolved upstream discrepancy. | Runtime-role DB guard test with both invalid writes. | `1f263af`, `4b5f2ee`; `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert`. |
| F-25 | Medium | FIXED | `application/reconciliation_queries.py:665` | Contract summary ignored posted P3.4 deliveries not yet reconciled. | Integration case posting receipt before creating reconciliation. | `9256797`; `test_contract_summary_includes_posted_receipts_before_reconciliation`. |
| F-26 | Medium | FIXED | `commands/contracts.py:180`; `purchase_orders.py:332`; `gate_entries.py:173-196`; `tickets.py:220-235`; `quality_inspections.py:252-282` | Create idempotency lookup after external validation and unnormalized digest inputs. | Retry-after-validation and normalization integration tests across modules. | `6e68764`; contract/PO/weighbridge/quality integration retry tests. |
| F-27 | Medium | FIXED | `backend/alembic/versions/0052_procurement_backfill_discrepancy_value_kind.py`; `0048_procurement_remove_currency_mismatch_category.py`; `docs/guides/backup-recovery.md:117-142` | 0047 defaulted existing numeric rows to text; 0048 had no pre-existing `currency_mismatch` handling. | Populated 0051→0052 backfill test and populated 0047 preflight/atomic-failure test; app path never generated category. | `3073af6`, `5d23db7`; `test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind`, `test_populated_0047_currency_mismatch_preflight_blocks_0048`. |
| F-28 | Medium | FIXED | `backend/alembic/versions/0042_procurement_receipt_gate_uniqueness.py`; `docs/guides/backup-recovery.md:101-142,153` | Populated 0042 duplicate gate receipts and populated downgrade failures lacked preflight/recovery procedure. | Runbook preflight queries; populated 0035 downgrade failure test proves atomic rollback; historical migrations unchanged by policy. | `0cbc9c0`, `5d23db7`; `test_populated_0035_downgrade_to_0034_fails_atomically_with_expired_job`; production recovery is backup restore. |
| F-29 | Low/Medium | FIXED | `backend/tests/concurrency/test_retention_*.py`, `test_fiscal_concurrency.py`; `tests/integration/procurement/test_*.py`; `tests/unit/iam/test_permission_registry.py`; `.github/workflows/ci.yml` | Conditional D10 races, privileged-only probes, sleep-based fiscal sync, substring-only D11 artifacts, registry/head metadata gaps. | Final CI proves strengthened assertions, runtime SQLSTATE probes, derived head, equality registry check, lock-wait polling, and Compose/Dockerfile/Caddy validation. | `265c3f3`, `3ebeab4`, `7d09746`, `3073af6`, `5d23db7`; retention race tests, `test_locked_date_validation_serializes_with_close`, `test_permission_registry`, deployment artifact tests. |
| F-34 | Medium | FIXED | `scripts/provision_ci_roles.py:124-160,350-380`; `Dockerfile:23-36`; `backend/requirements.prod.lock` | Reporting role could read raw import payload and party contact/address PII; default privileges granted future tables; runtime image installed dev/test tools. | Unit/integration privilege tests deny those tables; architecture tests assert prod-only lock/Dockerfile. | Implemented in `cdfc667`; `test_provision_ci_roles.py`, `test_provisioned_role_privileges.py`, `test_deployment_artifacts.py`. Independent external security audit not performed. |
| F-36 | High | FIXED | Render deploy log showed Dockerfile default CMD started uvicorn instead of `render_entrypoint.py`, missing `DatabaseSettings.url`; default command/entrypoint selection and `DATABASE_URL` fallback fixed in `f540ee1`. | Render/architecture regression tests (`24 passed`); `f540ee1`. | `f540ee1`; `test_render_entrypoint.py`, `test_deployment_artifacts.py`. Live Render redeploy still operator action. |
| F-35 | Low | FIXED | `docs/project/{STATUS.md,PHASE3-GATES.md,PHASE2-DECISIONS.md}`; `docs/adr/ADR-029...`; `scripts/verify_ci_evidence.py:28-56` | D10/D12 wording drift, stale CI snapshot, and evidence verifier omitted Phase 3 procurement suites. | Docs consistency test; evidence verifier parsed 1305 testcases and confirmed required P2/P3 suites. Pre-existing local `.gate-logs` edits remain untouched/uncommitted. | `3659721`, `f632706`; `test_d12_gate_status_is_consistent_across_documents`; canonical evidence in `REMEDIATION.md` and this commit. |

### 5.2 Blocked / accepted findings (owner / infrastructure gates)

| ID | Severity | Status | Location | Explanation / impact | Evidence / reproduction | Required action |
|---|---|---|---|---|---|---|
| F-19 | High | ACCEPTED | `docs/project/STATUS.md`; `docs/project/PHASE3-GATES.md`; `docs/project/PHASE2-DECISIONS.md`; `docs/adr/ADR-029-branch-authorization-implementation.md`; `backend/src/pyrb/modules/org/application/commands/branches.py` | Branch-level authorization remainders: ADR-029 is Proposed and procurement/inventory branch-scoped grants are deferred; owner direction recorded 2026-12-30 accepts a restricted single-branch posture with Operations console warning for multiple active branches (`0144e0c`, `f7d45bc`). Branch create/activate now also enforce one active branch transactionally (`0cff68b`). | `test_d12_gate_status_is_consistent_across_documents`; `test_single_branch_posture_blocks_second_active_branch_and_reactivation`; source review confirms org-scoped procurement grants and branch warning. | Multi-branch expansion requires ADR-029 branch-scoped grant implementation; do not self-approve broader scope. Direct DB inserts remain a schema escape hatch until an approved migration constraint. Impact: production authorization limited to single-branch posture. |
| F-30 | Medium | BLOCKED | `.github/workflows/retention.yml`; `scripts/run_scheduled_retention.py`; `POST /api/v1/operations/heartbeat`; `deploy/systemd/pyrb-retention.*`; `/operations` | D10/D1 retention has verified CLI, systemd timer templates, heartbeat/console support, and a **free GitHub Actions scheduled workflow + retention-only heartbeat route** (`263ad18`), but GitHub secrets are not configured and no production scheduled run/heartbeat exists yet; abandoned uploads accumulate if missing. | Workflow/script/route unit/architecture/integration tests pass; deployment evidence absent. | Operations owner must add `PYRB_LOGIN`/`PYRB_PASSWORD`/`PYRB_ORGANIZATION_ID` secrets, trigger `retention.yml`, and verify fresh `/operations` heartbeat (or install systemd timer); or explicitly accept residual risk. No paid Render Cron required. |
| F-31 | High | BLOCKED | `docs/guides/backup-recovery.md`; `deploy/systemd/run-backup.sh`; `pyrb-backup.*`; `/operations` | Automated encrypted backup timer/script and restore-drill heartbeat instructions are present, including a **free local PostgreSQL 17 restore path** from Render logical export (`docs/guides/backup-recovery.md`), but no restore drill has been executed; restorability/RPO/RTO remain unproven. | Runbook/scripts/tests present; status still **NOT YET REHEARSED** (2026-12-31). | Infrastructure/operations owner must perform and record a local scratch restore drill/heartbeat and measured RPO/RTO before production acceptance. If current Render plan exposes no export, no honest $0 path exists without self-hosted DB backup source. |
| F-32 | Medium | BLOCKED | `docker-compose.yml:16,23`; `/operations`; `docs/guides/deployment.md` | `pg_stat_statements` provisioning, Operations status API/console/heartbeat evidence are implemented, and free monitoring alternatives (free uptime monitor, Healthchecks.io dead-man's-switch, email/Discord webhooks, GitHub Actions failure emails) are documented, but no external monitor/alert delivery is provisioned or verified. | Compose/status API/UI tests pass; external alert delivery evidence absent. | Deployment owner must configure free monitors/alert destination, test one delivery, and record production observability evidence. |
| F-33 | Blocking | VERIFIED | `deploy/Caddyfile`; `deploy/render/Caddyfile`; `deploy/systemd/run-ingress-verify.sh`; `scripts/verify_ingress_limit.py` | D11 live HTTPS ingress verification was executed against the deployed Render frontend (`https://pyrb-web.onrender.com`) on 2026-12-30 (live `c9c37ee`); `verify_ingress_limit.py` exited 0 with `http_status=413 host=pyrb-web.onrender.com loopback=False` and no application problem code. Render `pyrb-api` is a private service and `pyrb-postgres` has `ipAllowList: []`. | Live probe output recorded in `REMEDIATION.md`; CI still validates Compose/Dockerfile/Caddy and frontend. | D11 technical verification is complete; record an `ingress` heartbeat for `/operations` visibility as an operator action and re-run the probe after any ingress configuration change. |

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
  `procurement.reconciliation_stale`. Historical calculation/receipt/quality
  rows are DB-immutable and protected by runtime-role tests.
- **Storage envelope:** canonical mass, receipt KG, inventory quantity, and
  quality fixed/tare mass reject values ≥ 1,000,000 before DB overflow (F-14).
- **Determinism:** repeated calculation yields identical lines, discrepancies,
  amounts, and SHA-256 source fingerprint.

## 7. Accounting scenario results

Expected values below are independent hand calculations; test names are existing
regression tests. Final execution evidence is CI run `52686406564` on `f20dd88`
(real PostgreSQL 17, least-privilege runtime role).

| Scenario | Input facts / rule | Independent expected outcome | Actual application result | Database state after execution | Test evidence | Status |
|---|---|---|---|---|---|---|
| 1. Ordinary procurement | Finalized 18,000 loaded / 8,000 empty ticket = 10,000 kg; moisture 17 vs ref 14; PKR 100/kg PO line; 3% deduction = 300 kg. | Physical 10,000; commercial 9,700; gross 1,000,000.00; adjustment 30,000.00; payable 970,000.00; inventory 10,000; no blocking discrepancy. | Reconciliation calculated/approved; settlement prepared with matching snapshot; supplier summary shows prepared amount and actual-payment `not_implemented`. | Posted receipt 10,000 kg, one inventory lot/movement/balance 10,000 kg; approved calculation snapshot 970,000; prepared settlement record; no payment row/status. | `test_reconciliation_happy_path_approval_settlement_and_supplier_summary` | PASS |
| 2. Moisture adjustment | Moisture 17 vs 14 direct percentage-point policy on 10,000 kg physical. | 3% of 10,000 = 300 kg; adjusted 9,700; payable 970,000.00; deduction row applied once. | Unit/direct policy and integration happy path produce one 300 kg deduction line and adjusted quantity 9,700. | Receipt quality snapshot adjusted 9,700; reconciliation adjustment row 300 kg; inventory balance remains 10,000. | `test_scenario_b_direct_percentage_point_deduction`, happy path | PASS |
| 3. Quality deductions | Two independent policies: MOISTA (18 vs 14 = 400 kg) + MOISTB (2 vs 1 = 100 kg) on 10,000 kg. | Total deduction 500 kg; commercial 9,500; payable 950,000.00; two adjustment rows; inventory 10,000. | Both policy lines computed separately and combined; calculation and approval succeed with no duplicate application. | Two adjustment snapshot rows (400 + 100 kg); inventory movement/balance unchanged at 10,000 kg; approved payable reflects 9,500 kg. | `test_multiple_quality_deduction_components_are_consumed_once`; unit Scenarios A–D | PASS |
| 4. Conflicting evidence | PO price 105 vs contract 100; or reinspection supersedes quality decision after calculation. | Blocking discrepancy; approval rejected as stale/unresolved; upstream resolution returns 409 `discrepancy_requires_upstream_correction`; history preserved. | Calculation records blocking discrepancy; approval/recalculation behavior follows stale/upstream-correction rules; prior calculation snapshot retained. | Open blocking discrepancy row; reconciliation not approved while blocked; historical calculation/quality decision rows remain readable; superseded evidence preserved. | `test_price_mismatch_blocking_correction_recalculation_and_snapshot_preservation`, `test_source_evidence_invalid_after_quality_reinspection_blocks_approval` | PASS |
| 5. Multiple receipts | Two posted receipts 10,000 kg (9,700 commercial) + 5,000 kg (4,900 commercial) against 25,000 kg PO. | Received 15,000; commercial 14,600; payable 1,460,000.00; outstanding 10,000; one warning discrepancy; two snapshots, no double count. | Both receipts aggregated once; under-receipt warning visible; summary quantities/amounts match. | Two posted receipt rows and two reconciliation receipt snapshots; inventory 15,000 kg total; one open warning discrepancy; no blocking discrepancy. | `test_multiple_partial_deliveries_under_receipt_warning_and_summary`; unit aggregation test | PASS |
| 6. Decimal/rounding boundaries | 300 maund × 37.32417216 kg/maund; PKR 4,500/maund; half-even 0.005→0.00, 0.015→0.02; values at 1,000,000 envelope. | Payable 1,205,653.00; contracted 11,197.251648 kg; outstanding 1,197.251648; values ≥ 1,000,000 rejected. | Exact Decimal conversion/rounding matches independent values; boundary inputs rejected with validation errors. | Calculation line stores canonical 11,197.251648 and payable 1,205,653.00; invalid mass never reaches persistence. | `test_maund_unit_conversion_precision_and_zero_deduction_snapshot`, rounding unit tests, F-14 boundary tests | PASS |
| 7. Cancellation/supersession | Approved reconciliation/preparation; supersede creates new draft; contract amended later; cancel prep with reason, then prepare new. | Old approved calculation/preparation immutable; old reconciliation superseded; old prep untouched until explicit cancel; new scope prep blocked while old active; new prep differs. | Supersession creates linked draft; old snapshot preserved; cancel requires reason; new preparation allowed only after old cancellation. | Old reconciliation status superseded, old expected keys preserved; old settlement cancelled with reason and historical row; new draft/preparation rows separate. | `test_supersession_preserves_settlement_and_blocks_duplicate_scope_obligation`, `test_contract_edit_after_approval_preserves_snapshot_and_settlement` | PASS |
| 8. Settlement preparation | Approved 970,000.00 reconciliation; prepare with notes/idempotency key. | Prepared status only (never `paid`), amounts/supplier/branch/currency/snapshot match approved calc; same key/payload same id; different payload 409; duplicate active 409; audit `payment_executed=false`. | Prepare returns prepared obligation with idempotent replay and conflict behavior; no payment execution state exists. | Settlement row status `prepared`, matching gross/adjustment/payable, linked approval/calculation; audit event records preparation with `payment_executed=false`; no payment table/row. | `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`, `test_prepare_unapproved_errors` | PASS |
| 9. Invalid/incomplete inputs | Missing evidence, invalid unit factor, negative/zero quantities, malformed snapshot, unsupported adjustments, mismatched supplier/product/inventory/currency, unapproved prepare. | Reject at correct boundary (422/409); no payable manufactured; blocking discrepancies for source mismatch. | Validation and blocking-discrepancy paths fail closed; prepare on unapproved rejected; unsupported/tampered conversions rejected. | No invalid calculation/approval/settlement rows committed; blocking discrepancy rows persisted where required; immutable source history unchanged. | Unit invalid/mismatch tests, `test_non_mass_or_tampered_unit_conversion_fails_closed`, invalid input integration tests | PASS |
| 10. Concurrent operations | Barrier-started PostgreSQL races: calculation, reversal, quality supersession, amendment, resolution, approval, settlement, create, evaluation locks. | One deterministic outcome per invariant; identical retries return same row; competing keys return duplicate errors; no deadlocks. | All concurrency suites pass on both Python versions with 111 tests; lock-wait probes prove evaluation holds share locks and serialization. | Exactly one current calculation/approval/settlement/audit outcome per invariant; no partial/losing rows committed; lock waits observed via `pg_stat_activity`. | `backend/tests/concurrency/test_procurement_*`, `test_evaluation_takes_shared_locks_on_active_spec_and_policy`, CI run `52686406564` | PASS |

## 8. Database integrity findings

- **Verified enforced:** composite org/branch FKs and unique keys on P3.1–P3.5
  tables including migration 0051; P3.2 `weighment_event` append-only and
  finalized-ticket immutability triggers (0049); P3.5 approval/discrepancy
  guards (0050); cross-table reconciliation scope guards (0047); immutable
  calculation/line/receipt/adjustment/discrepancy snapshots; unique live/
  approved scope rules; settlement-to-approved snapshot consistency; P3.3
  quality integrity triggers; P3.4 gate/destination/branch/owner-custody
  guards.
- **Runtime-role proof:** integration probes execute invalid updates/deletes/
  inserts through both privileged setup roles and the least-privilege runtime
  role, asserting exact SQLSTATE (`23514` trigger/check, `23505` unique,
  `42501` missing grant). No runtime-behavior test relies only on an owner role.
- **Fixed integrity gaps:** F-20, F-21, F-24 closed by forward migrations and
  runtime-role tests. F-27 numeric discrepancy backfill and fail-safe
  currency-category preflight are tested on populated databases.
- **Immutability:** historical calculation snapshots, lines, receipt evidence,
  adjustments, measurement history, quality evidence, and prior settlements
  survive recalculation/amendment/supersession/cancellation; no payment state
  exists.
- **Migration edge policy:** F-28 documents preflight checks and backup-restore
  recovery; populated downgrade tests prove atomic failure rather than silent
  corruption. Production recovery does not use destructive downgrade.

## 9. Transaction and concurrency results

- Each command handler owns one transaction; audit, idempotency, state, and
  inventory writes roll back together. Rollback tests inject audit failures for
  calculation/approval/settlement/receipt/quality and verify no partial state.
- Lock order matches P3.4/P3.5 docs: reconciliation → receipts sorted by id →
  gate → ticket → inspection → decision → PO → contract allocation advisory →
  contract → inventory balance; settlement adds scope advisory lock. Quality
  evaluation acquires `FOR SHARE` on active specification/policies before
  reading them (F-22).
- Concurrency proofs use real PostgreSQL, barriers, and observable lock-wait
  probes (`pg_stat_activity` polling; no fixed synchronization sleeps). Final
  CI executed 111 concurrency tests; F-22 regression proved evaluation waits on
  active spec/policy share locks while retirement holds exclusive locks.
- Idempotency under races: same-key create retries return the same record or
  conflict correctly; different-key duplicate scope maps to
  `procurement.reconciliation_duplicate` (F-07); same-key concurrency across
  contract/PO/gate/ticket/quality creation is covered.

## 10. Test-quality assessment

**Strengths:** mandatory marker-union gate rejects skipped/xfailed suites;
real PostgreSQL integration/concurrency/migrations/least-privilege tests;
independent hand-calculated expected values; boundary/rollback/authz/tenant
coverage; runtime-role SQLSTATE probes; deployment artifact configuration is
validated by Compose/Dockerfile/Caddy tools in CI.

**Resolved weaknesses (F-29/F-35):**
- D10 retention races now assert explicit outcomes (purged counts, job status,
  audit count) and fail if neither side mutates.
- Fiscal concurrency lock test now polls an observable lock wait instead of
  `time.sleep(0.5)` synchronization.
- Permission registry test asserts equality between registered and seeded
  capabilities; frozen-seed migration list includes 0033; migration head tests
  derive the current head rather than hardcoding `0048`.
- Runtime-role probes added across P3.2/P3.3/P3.4/P3.5 guard tests; privileged
  probes retained only to verify trigger/constraint semantics where the runtime
  role has no grant.
- CI validates `docker compose --env-file .env.example config --quiet`, builds
  the Dockerfile image, and runs `caddy validate`; static Python tests also
  check required env keys, Compose topology, Caddy body-limit/header directives,
  and brace balance.
- Evidence verifier requires Phase 3 procurement suites; final CI marker-union
  gate executed **1328/1328 tests, 0 skipped/xfailed**. Frontend typecheck and
  Vite production build also passed on the final code commit.
- New regression tests are narrow; the only remaining unverified area is live
  production infrastructure (D11/backup/monitoring), not local test coverage.

## 11. Migration verification

- **Linear history:** single chain `0001`→`0052`; architecture tests check
  unique revisions, linear reachability, frozen literals, and shape rules.
- **CI migration proof:** fresh database `upgrade head` → `downgrade base` →
  `upgrade head`; mid-revision `0010`→head; populated legacy `0010` fixture
  with users/org/branch/warehouse/roles/grants/membership/audit/lock state
  upgraded to head preserving data; populated 0032 branch migration and
  populated 0034→head D10 migration tests; ORM constraint/index name parity and
  OpenAPI export.
- **New populated migration tests:** `test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind`
  proves numeric `value_kind` backfill; `test_populated_0047_currency_mismatch_preflight_blocks_0048`
  proves documented preflight detection and atomic failure on unsupported
  rows; `test_populated_0035_downgrade_to_0034_fails_atomically_with_expired_job`
  proves populated downgrade refusal preserves version/data.
- **0042/0048 preflight:** `docs/guides/backup-recovery.md:117-142` gives exact
  read-only duplicate active-receipt and `currency_mismatch` queries and
  operator escalation/repair procedure; automatic destructive data repair was
  not invented, and historical migrations were not modified.
- **Operational recovery:** migration DDL is transactional; failed migration
  recovery is stop writes → preserve evidence → restore verified pre-migration
  backup → retry/rollback image. Runbook is present; rehearsal remains blocked
  (F-31). Passing migration tests are not proof a production backup restores.

## 12. Production operations assessment

- **Environment/config:** `.env.example` placeholders rejected by provisioning
  (F-15); production guards enforce non-debug, docs disabled, JSON logs, secure
  cookies, no SQL echo. Runtime image installs only runtime-only locked
  dependencies (`backend/requirements.prod.lock`, F-34 `cdfc667`).
- **Database/pooling:** SQLAlchemy sync engine, READ COMMITTED, pool_pre_ping,
  statement/idle timeouts, configurable pool sizing; D4 sizing guidance exists.
- **Health checks:** `/healthz` liveness (no DB) and `/readyz` DB readiness;
  Compose app healthcheck uses `/readyz` (F-16); Caddy depends on app healthy.
- **Logging/error visibility:** structured JSON logs with correlation/scrubbing
  and access logs; `/operations` exposes assurance status and heartbeats, but
  external error tracker/uptime monitor is not provisioned (F-32).
- **Monitoring:** Compose preloads `shared_preload_libraries=pg_stat_statements`
  and init script creates the extension (`docker-compose.yml:16,23`,
  `deploy/postgres-init/01-pg_stat_statements.sql`); deployment guide documents
  `SHOW shared_preload_libraries;`, `SHOW compute_query_id;`, and extension
  checks. External uptime/error/disk/backup alerting remains a deployment-owner
  prerequisite (F-32).
- **Backups/restore:** `docs/guides/backup-recovery.md` specifies RPO ≤24h,
  RTO ≤4h, encrypted nightly `pg_dump`, offsite copy, restore procedure,
  preflight, failed-migration recovery, and evidence fields; deployment guide
  requires backup before every migration (`0cbc9c0`); `deploy/systemd/run-backup.sh`
  and timer templates record backup/restore heartbeats (`0144e0c`). No restore
  drill evidence exists — **NOT YET REHEARSED / BLOCKED** (F-31).
- **Retention/D10:** 90-day policy approved in
  `docs/project/PHASE2-DECISIONS.md`; migration 0035/code/tests verify
  expiration/payload clearing/audit. `deploy/systemd/pyrb-retention.*` and
  `/operations` manual/heartbeat integration implement the practical scheduler
  path (`0144e0c`, `f7d45bc`); no production timer/Cron has been installed or
  verified yet (F-30 **BLOCKED**). No automatic deletion policy invented.
- **Deployment/rollback:** single-host Compose topology, non-root image, private
  app/worker/postgres, Caddy-only ingress, trusted proxy IP, single uvicorn
  worker. CI validates Compose config, Dockerfile build, and Caddyfile.
  Production rollback uses restore-from-backup, not destructive downgrade.
- **Runtime privileges:** explicit table/column grants and role attributes
  enforced in CI; `assert_least_privilege.py` verifies non-superuser/non-owner
  and audit mutation denials. F-34 fixed (`cdfc667`): reporting role loses raw
  import-row/PII table grants and default future-table grants; runtime image
  uses runtime-only lock. Independent external review remains an owner item.
- **Ingress/request-size limits:** Caddy 1 MiB `request_body` and app 1 MiB
  middleware are consistent; app port private, single worker, trusted proxy IP;
  static/CI artifact checks, Render target, and periodic probe/heartbeat script
  are present (`0144e0c`, `f7d45bc`). The Render frontend is publicly deployed at
  `https://pyrb-web.onrender.com`; live ingress-limit verification passed on
  2026-12-30 (`http_status=413 host=pyrb-web.onrender.com loopback=False`,
  `INGRESS_VERIFIED`; F-33 **VERIFIED**; heartbeat record remains an operator
  action).

## 13. D10 and D11 decisions

### D10 — abandoned upload retention

- **Policy approval:** `docs/project/PHASE2-DECISIONS.md` (owner approvals
  2026-12-16) records the owner-approved 90-day abandonment policy; audit does
  not treat it as an unapproved guess.
- **Implementation:** migration 0035 adds terminal `expired` state/transitions;
  retention operation expires `uploaded`/`preview_ready` jobs idle >90 days
  under parent-job lock, records same-transaction `mdm.import.expired` audit,
  clears raw payload bytes, preserves job/row/audit history (pending rows become
  failed with `mdm.import_payload_expired`); tests cover boundaries, idempotency,
  org scope, rollback, concurrency, fresh/populated upgrade/downgrade safety.
- **Residual operational gap:** systemd timer/service templates and the
  Operations console heartbeat/manual path are implemented (`0144e0c`,
  `f7d45bc`), but no production scheduler has been installed/verified by the
  infrastructure/operations owner. Abandoned uploads can accumulate if the timer
  is not installed.
- **Decision status:** policy **ACCEPTED**; implementation **VERIFIED** (CI);
  repository automation ready; deployed scheduling **BLOCKED** (F-30).

### D11 — Caddy and ingress limit verification

- Inspected `deploy/Caddyfile`, `docker-compose.yml`, `Dockerfile`,
  `scripts/verify_ingress_limit.py`, body-limit middleware/tests, and deployment
  guide. Caddy is sole host-published ingress (80/443), app 8000 private,
  single worker, trusted proxy IP, Caddy `request_body max_size 1MiB`, app
  middleware 1 MiB; probe distinguishes ingress 413 from application problem
  code. CI validates Compose config, Dockerfile build, and Caddyfile.
- **The Render frontend is publicly deployed at `https://pyrb-web.onrender.com`**
  (all three Render services were live on `c9c37ee` after the 2026-12-30
  provisioning remediation). The live D11 probe was executed against that
  frontend: `python scripts/verify_ingress_limit.py --base-url
  https://pyrb-web.onrender.com` exited `0` with
  `http_status=413 host=pyrb-web.onrender.com loopback=False` and
  `INGRESS_VERIFIED` (no application problem code). Render `pyrb-api` remains a
  private service with no public URL and `pyrb-postgres` has `ipAllowList: []`.
  Static/middleware/CI checks and the live probe together establish D11;
  recording an `ingress` heartbeat for `/operations` remains an operator action.
- **Decision status:** **VERIFIED (2026-12-30)** (F-33 technical verification
  complete; probe timer/heartbeat and `/operations` evidence surface remain in
  place for recurring operator assurance `0144e0c`, `f7d45bc`).

## 14. Known limitations

- Phase 3 intentionally excludes actual supplier payment execution, payment
  vouchers/AP ledger, GL/journal, tax withholding/filing/remittance, bank/cash
  integration, supplier balance settlement, and inventory valuation/production.
- P3.1 capabilities are organization-scoped; owner accepted a restricted
  single-branch posture for initial deployment (F-19). Branch grants must be
  implemented before multi-branch expansion; branch consistency is enforced on
  references and DB composite FKs (F-21). Operations console warns when more
  than one active branch exists.
- Settlement preparation is a proposed obligation only; supersession leaves
  prior preparation active until explicit cancellation.
- One uvicorn worker per host; login rate limiter is in-process (DB throttle
  shared). Multiple replicas require shared limiter storage and a new ADR.
- Migrations that remove/rewrite data or seeded permissions are not safely
  downgradable on populated databases; production recovery is backup restore.
- F-34 repository least-privilege hardening is fixed (`cdfc667`); an independent
  external security audit remains an owner assurance item.
- Local Termux cannot execute PostgreSQL/Docker gates; CI is authoritative.

## 15. Remaining blockers

1. **F-19 / D12:** single-branch posture accepted by owner direction
   2026-12-30; multi-branch expansion remains blocked until ADR-029
   branch-scoped grants are implemented.
2. **F-31:** restore drill not rehearsed; backup restorability/RPO/RTO not
   evidenced despite runbook/backup script/timer artifacts being present.
3. **F-32/F-30:** external monitoring/alerting and deployed D10/D1 retention
   scheduling remain uninstalled/unverified by the infrastructure owner.
4. **F-33 / D11:** technical ingress verification passed on 2026-12-30
   (`http_status=413 host=pyrb-web.onrender.com loopback=False`); recording the
   ingress heartbeat for `/operations` remains an operator action. The Render
   API provisioning blocker is resolved on live commit `c9c37ee`.
5. **F-34:** repository least-privilege hardening is fixed (`cdfc667`);
   independent external security audit remains an owner assurance item.

No confirmed Critical/High functional or database-integrity defects remain open
in repository code; the remaining blockers are operational execution/deployment
evidence gates (F-30..F-32) and the single-branch restriction accepted by owner
direction (F-19).

## 16. Final go/no-go recommendation

**NOT READY.**

The Phase 3 implementation passes the final audited code CI matrix
(`52686406564` on `f20dd88`: 638 unit/architecture, 584 integration/db,
111 concurrency, 8 legacy-upgrade, marker-union 1328/1328, 0 skipped;
frontend typecheck/build and Compose/Dockerfile/Caddy validation passed), and
31 findings are fixed (plus F-19 accepted under the restricted single-branch
posture). However production acceptance requires operational evidence that is
not yet recorded: D11 live ingress, backup/restore rehearsal, deployed D10
scheduler, and external monitoring/alerting remain blocked. Green CI is not a
substitute for those gates.

**Phase 4 status: PHASE 4 MUST WAIT.** Phase 3 acceptance must be explicitly
established by the owner after blockers are resolved or formally accepted;
until then Phase 4 planning/implementation must not begin.
