# Phase 3 Acceptance Checklist

Audit date: 2026-12-27; practical closeout recorded 2026-12-30. Baseline commit:
`a57a346` (branch `main`). Final audited code commit:
`f20dd88def3c914cc20becef567e3252811be5d2`. Final code CI: run `52686406564` —
SUCCESS on Python 3.12/3.14 and PostgreSQL 17, with frontend typecheck/build
also passing. Evidence
references are in `REMEDIATION.md` and
`docs/phase-3/PHASE_3_AUDIT_REPORT.md`. A `PASS` requires the evidence cited;
static configuration or green CI alone is not treated as production acceptance.

## Functional correctness

- [PASS] Reconciliation creation, calculation, recalculation, approval,
  cancellation, and supersession transitions are implemented and covered.
  Evidence: `backend/tests/integration/procurement/test_reconciliations.py`,
  `backend/tests/unit/procurement/test_reconciliation_rules.py`; lifecycle
  fixes F-10/F-11 in `9508ecc`, `8510c19`.
- [PASS] Discrepancy workflow blocks approval on open blocking discrepancies and
  upstream-correction types cannot be exception-resolved. Evidence:
  `test_price_mismatch_blocking_correction_recalculation_and_snapshot_preservation`,
  `test_source_evidence_invalid_after_quality_reinspection_blocks_approval`,
  migration 0050 guard test.
- [PASS] Missing/duplicate/malformed deduction evidence and unmatched receipt-line
  evidence fail closed or persist as blocking discrepancies. Evidence: F-01..F-04
  (`ecc23e6`, `8543b86`, `9a5f373`, `819d877`), `test_missing_deduction_components_with_nonzero_deduction_are_blocking`,
  `test_duplicate_deduction_snapshot_is_blocking_and_not_applied_twice`,
  `test_malformed_deduction_snapshot_fields_are_blocking_not_db_errors`,
  `test_unmatched_receipt_line_is_blocking`.
- [PASS] P3.2 reweigh provenance is preserved; gate-entry identity/metadata is
  locked while a ticket is active; P3.3 cannot submit review before evaluation
  and preserves conditional-acceptance justification. Evidence: `8b33356`,
  `050a991`, `9508ecc`, `8510c19`; `test_reweigh_preserves_prior_reweigh_provenance`,
  `test_gate_entry_is_locked_once_ticket_exists`,
  `test_submit_review_requires_evaluated_inspection`,
  `test_conditional_acceptance_preserves_override_reason_for_receiving`.
- [PASS] Contract reconciliation summary includes posted P3.4 receipts awaiting
  reconciliation without double counting (F-25). Evidence: `9256797`;
  `test_contract_summary_includes_posted_receipts_before_reconciliation`.
- [PASS] Create idempotency lookup precedes mutable external validation and
  digests use normalized fields across P3.1/P3.2/P3.3 handlers (F-26).
  Evidence: `6e68764`; contract/PO/weighbridge/quality integration retry tests.

## Accounting correctness

- [PASS] Decimal arithmetic, one final ROUND_HALF_EVEN money quantization, and
  exact KG precision are documented and independently expected-value tested.
  Evidence: `test_maund_pricing_conversion_and_rounding_boundary`,
  `test_compute_payable_amount_zero_quantity_and_half_even`.
- [PASS] Physical, inspected, accepted, inventory, commercial payable, quality
  deduction, remaining, outstanding, and reversed quantities remain distinct.
  Evidence: `test_physical_quantity_remains_distinct_from_commercial_payable_quantity`,
  `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`.
- [PASS] Moisture and multi-component quality deductions are consumed exactly
  once from the pinned receipt snapshot. Evidence:
  `test_multiple_quality_deduction_components_are_consumed_once`,
  `backend/tests/unit/procurement/test_quality_rules.py` Scenarios A–D.
- [PASS] Settlement preparation matches the approved calculation snapshot and
  never implies payment execution. Evidence:
  `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`,
  `test_prepare_unapproved_errors`.
- [PASS] Canonical mass inputs are bounded to the `NUMERIC(18,12)` storage
  envelope (F-14, `bf6529e`; boundary tests in weighbridge/quality/receipt/
  inventory unit suites).
- [PASS] Actual payment execution, AP ledger, GL, and tax are explicitly outside
  Phase 3 scope and are not implemented or represented as executed. Evidence:
  audit report §14 and procurement README boundaries.

## Data integrity

- [PASS] P3.5 snapshot/lifecycle immutability, cross-table scope/amount guards,
  and discrepancy value typing are enforced and tested. Evidence: migrations
  `0044`–`0052`; `test_database_immutability_and_constraint_guards`,
  `test_database_immutability_append_only_and_receipt_guards`.
- [PASS] P3.4 receipt/inventory consistency and P3.3 quality integrity triggers
  remain in place and covered by integration tests. Evidence:
  `test_database_immutability_and_append_only_guards`,
  `test_database_destination_branch_and_owner_custody_guards` (runtime role,
  exact SQLSTATE assertions).
- [PASS] P3.2 `weighment_event` append-only and finalized `weighbridge_ticket`
  immutability triggers block mutation (F-20). Evidence: migration 0049
  (`1640ec2`); runtime-role `test_runtime_role_cannot_mutate_weighment_history_or_finalized_ticket`
  (`c3298ef`) asserts update trigger `23514` and delete privilege denial `42501`.
- [PASS] Branch-scoped references on gate entries, quality inspections, purchase
  receipts, and inventory movements/balances enforce composite organization+branch
  FKs/unique keys and line guards (F-21). Evidence: migration 0051 (`9651a57`);
  FK/guard assertions in `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert`,
  plus CI populated migration/schema parity.
- [PASS] Database guards block cross-reconciliation approval calculation and
  direct INSERT of resolved upstream discrepancy (F-24). Evidence: migration
  0050 (`1f263af`, trigger replace `4b5f2ee`);
  `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert`.
- [PASS] Runtime-role DB-guard proof is present across P3.2–P3.5 guard tests;
  privileged engines are used only to verify trigger semantics where runtime
  grants intentionally deny the operation (F-29). Evidence: `3ebeab4`,
  `c3298ef`, `7d09746`; lists in audit report §8/§10 and migration test files.

## Transaction correctness

- [PASS] Multi-step handlers commit atomically with business audit/idempotency
  rows; rollback boundaries are tested for calculation, approval, settlement
  preparation, receipt posting/reversal, and quality finalization. Evidence:
  `test_rollback_boundaries_for_p3_5_operations`,
  `test_create_and_reverse_failure_boundaries_roll_back`.
- [PASS] Lock order is documented and applied consistently for reconciliation,
  receipts, gate/ticket/inspection/decision, PO, contract allocation advisory
  lock, contract, and inventory balance; duplicate-scope create race maps to
  `procurement.reconciliation_duplicate` (F-07, `c8828c1`, `0dae490`).

## Concurrency

- [PASS] Deterministic barrier/lock-wait PostgreSQL concurrency tests cover
  calculation, receipt reversal, quality supersession, contract amendment,
  discrepancy resolution, approval, settlement preparation, idempotent create
  races, retention races, and evaluation share locks; no fixed synchronization
  sleeps remain. Evidence: `backend/tests/concurrency/test_procurement_*`,
  `test_retention_*`, `test_fiscal_concurrency.py`; final CI 111 concurrency
  tests passed (`52686406564`).
- [PASS] Quality evaluation takes documented `FOR SHARE` locks on active
  specification/policy rows so concurrent retirement cannot race evaluation
  (F-22). Evidence: `7709da3`;
  `test_evaluation_takes_shared_locks_on_active_spec_and_policy`.

## Migration safety

- [PASS] Fresh database upgrade/downgrade/upgrade chain, documented 0010
  mid-revision upgrade, populated 0010→head legacy upgrade, populated
  0032/0034/0035/0047/0051 tests, schema parity, and OpenAPI export run in CI.
  Evidence: `.github/workflows/ci.yml`; final run `52686406564` (8
  legacy-upgrade tests passed; marker-union 1328/1328).
- [PASS] Migrations 0044–0052 are linear, preserve prior snapshots, and have
  shape/frozen-seed checks; Alembic metadata imports all Phase 3 model modules
  (F-17, `8e9d902`). Evidence:
  `backend/tests/architecture/test_migration_history.py`;
  `test_alembic_env_imports_every_module_model_file`.
- [PASS] Populated migration edge handling is documented and tested: 0052
  numeric `value_kind` backfill, 0047→0048 `currency_mismatch` preflight and
  atomic failure, 0035 populated downgrade atomic failure, and 0042 duplicate
  active-receipt preflight. Evidence: `3073af6`, `5d23db7`,
  `test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind`,
  `test_populated_0047_currency_mismatch_preflight_blocks_0048`,
  `test_populated_0035_downgrade_to_0034_fails_atomically_with_expired_job`,
  `docs/guides/backup-recovery.md:101-142` (F-27/F-28).
- [BLOCKED] Production backup checkpoint, restore drill/rehearsal, measured
  RPO/RTO, and failed-migration recovery evidence are absent; runbook states
  **NOT YET REHEARSED**. Evidence: `docs/guides/backup-recovery.md:153`;
  F-31. Migration downgrade is not a production recovery strategy per policy.

## Test quality

- [PASS] Final CI runs unit/architecture (638), integration/db (584),
  concurrency (111), legacy-upgrade (8), least-privilege probe, OpenAPI export,
  marker-union coverage gate (1328/1328 executed, 0 skipped/xfailed), and
  frontend typecheck/build. Evidence: CI run `52686406564` on `f20dd88`.
- [PASS] Existing domain tests use independent hand-calculated expected values,
  not the production calculation function. Evidence: audit report §6–§7; unit
  tests in `test_reconciliation_rules.py` and `test_quality_rules.py`.
- [PASS] D10 retention race tests assert explicit outcomes, fiscal concurrency
  uses observable lock-wait polling rather than fixed sleeps, frozen-seed list
  includes 0033, permission registry asserts equality, and migration head tests
  derive current head (F-29). Evidence: `265c3f3`, `3ebeab4`, `3073af6`,
  `5d23db7`; tests in `test_retention_*`, `test_fiscal_concurrency.py`,
  `test_permission_registry.py`, `test_import_expiration_migration.py`.
- [PASS] D11 deployment artifacts are validated in CI, not only substring
  assertions: Compose config, Dockerfile build, and Caddy validation run in
  `.github/workflows/ci.yml`; static tests cover env keys, topology,
  body-limit/header directives, and brace balance. Evidence: `3ebeab4`, run
  `52686406564` steps `docker compose --env-file .env.example config --quiet`,
  `docker build -t pyrb:ci .`, `caddy validate` (`Valid configuration`), and
  frontend TypeScript/Vite build.

## Operational readiness

- [PASS] Operations assurance console (`/operations`) and status API provide
  live database/`pg_stat_statements` checks, retention/backup/restore/ingress
  heartbeat freshness, branch posture warning, and permission-gated manual
  retention. Evidence: `0144e0c`, `f7d45bc`, `f20dd88`;
  `test_operations_status.py`, `test_operations_status_classification.py`,
  frontend CI build.
- [PASS] Deployment artifacts exist and are validated: non-root Dockerfile,
  private Compose topology, Caddy 1 MiB body limit, single uvicorn worker,
  trusted proxy IP, worker entrypoint, Render target, and exact D11 probe
  command. Evidence: `test_deployment_artifacts.py`; CI run `52686406564`
  deployment validation.
- [PASS] Template placeholder secrets are rejected during provisioning (F-15,
  `803e407`); app healthcheck uses `/readyz` DB readiness (F-16, `aa4191e`);
  bootstrap password source documentation corrected (`9b71f87`). Evidence:
  `scripts/provision_ci_roles.py`, `docker-compose.yml`, deployment guide tests.
- [PASS] Render API provisioning failure (SQLSTATE `42501` on rerun) fixed in
  `401adf8`: existing roles are validated and updated only for LOGIN/PASSWORD,
  passwords use client-side SCRAM verifiers, and failures report safe
  phase/operation/SQLSTATE/redacted diagnostics. Frontend/backend Operations API
  contract and authorization tests are in `c9c37ee`. CI run `52703706017` on
  `c9c37ee` is green (Python 3.12/3.14 + PostgreSQL 17; 647 unit/architecture,
  592 integration/db, 111 concurrency, 8 legacy-upgrade, marker-union
  1345/1345; frontend build and deployment validation passed). Render
  `pyrb-api`/`pyrb-web`/`pyrb-worker` are live on `c9c37ee`; API pre-deploy
  logged `provisioned least-privilege roles: pyrb_app, pyrb_report`. Evidence:
  `REMEDIATION.md` 2026-12-30 section.
- [PASS] Backup/recovery runbook, automated backup/retention/ingress systemd
  timer/script templates, pre-migration backup requirement, and
  `pg_stat_statements` Compose provisioning are committed and expose heartbeat
  status in `/operations`. Evidence: `0cbc9c0`, `0144e0c`, `f7d45bc`;
  `docs/guides/backup-recovery.md`, `docs/guides/deployment.md`,
  `deploy/systemd/`, `deploy/postgres-init/01-pg_stat_statements.sql`.
- [PASS] D11 live HTTPS ingress verification passed against the deployed Render
  frontend (`https://pyrb-web.onrender.com`) on 2026-12-30:
  `python scripts/verify_ingress_limit.py --base-url https://pyrb-web.onrender.com`
  exited `0` with `http_status=413 host=pyrb-web.onrender.com loopback=False` and
  `INGRESS_VERIFIED` (no application problem code; F-33 verified). Render API is
  a private service, PostgreSQL `ipAllowList` is empty, and all three Render
  services were live on `c9c37ee` after the provisioning remediation. Evidence:
  `REMEDIATION.md` 2026-12-30 section. Recording the `/operations` ingress
  heartbeat remains an operator action.
- [BLOCKED] Restore drill/rehearsal is not executed; external monitoring/
  alerting is not provisioned/verified; D10/D1 retention has no configured
  production schedule/heartbeat yet (F-30/F-31/F-32). Repository free paths are
  now present: GitHub Actions `retention.yml` + retention-only heartbeat route
  (`263ad18`), local PostgreSQL 17 restore runbook from Render logical export
  (`docs/guides/backup-recovery.md`), free monitoring guidance
  (`docs/guides/deployment.md`), and single-branch command guard (`0cff68b`).
  Evidence: deployment guide monitoring/retention sections, backup runbook,
  Compose/worker source; operator execution/secret configuration still needed.
- [PASS] Reporting role no longer reads raw import payload or party
  contact/address PII tables; implicit default future-table grants are removed;
  runtime image installs runtime-only locked dependencies (F-34, `cdfc667`).
  Evidence: `scripts/provision_ci_roles.py`, `backend/requirements.prod.lock`,
  `Dockerfile`, `test_provision_ci_roles.py`,
  `test_provisioned_role_privileges.py`, `test_deployment_artifacts.py`.
  Independent external security audit remains an owner assurance item.

## Documentation

- [PASS] Audit report, acceptance checklist, module README, API examples,
  remediation register, and final handoff are present and evidence-backed.
  Evidence: `docs/phase-3/PHASE_3_AUDIT_REPORT.md`, this checklist,
  `REMEDIATION.md`, `backend/src/pyrb/modules/procurement/README.md`.
- [PASS] D12 gate status is consistent across STATUS/PHASE3-GATES/
  PHASE2-DECISIONS/ADR-029 (OPEN/Proposed); D10 wording/acceptance and CI
  snapshot/evidence tooling drift fixed (F-35). Evidence: `3659721`, `f632706`,
  `test_d12_gate_status_is_consistent_across_documents`; final CI marker-union
  gate executed 1328/1328 tests; canonical evidence in `REMEDIATION.md`.
- [BLOCKED] D12/ADR-029 branch-scoped grant implementation remains outstanding
  for multi-branch expansion (F-19). Owner direction 2026-12-30 accepted the
  restricted single-branch posture; Operations console warns when multiple
  active branches exist. Documentation records this honestly as OPEN/restricted.

## Outstanding decisions

- [ACCEPTED] D12/ADR-029 restricted single-branch posture recorded by owner
  direction 2026-12-30 (F-19); multi-branch expansion remains blocked until
  branch-scoped grants are implemented.
- [ACCEPTED] D10 owner-approved 90-day policy is recorded in
  `PHASE2-DECISIONS.md`; implementation is verified, but daily scheduling
  remains an operations-owner action (F-30).
- [VERIFIED] D11 live ingress proof (F-33) passed 2026-12-30; recording the
  production ingress heartbeat in `/operations` remains an operator action.
- [BLOCKED] Backup/restore rehearsal, external monitoring/alerting, and
  production infrastructure confirmation (F-31/F-32).
- [ACCEPTED] F-34 repository least-privilege hardening is fixed (`cdfc667`);
  independent external security audit remains an owner assurance item.

## Checklist result

**Overall: NOT READY.** All repository-actionable findings are FIXED or
VERIFIED (or ACCEPTED under the recorded single-branch restriction for F-19);
latest code CI `52703706017` on `c9c37ee` is green (647 unit/architecture, 592
integration/db, 111 concurrency, 8 legacy-upgrade, marker-union 1345/1345, 0
skipped; frontend typecheck/build and Compose/Dockerfile/Caddy validation
passed; earlier final-audit code run `52686406564` on `f20dd88` was also
green). Mandatory
gates remain blocked for backup/restore rehearsal (F-31), deployed D10
scheduler and external monitoring/alerting (F-30/F-32), and the accepted
single-branch restriction (F-19); D11 live ingress verification passed on
2026-12-30 (`http_status=413 host=pyrb-web.onrender.com loopback=False`,
`INGRESS_VERIFIED`). See `docs/phase-3/PHASE_3_AUDIT_REPORT.md` and
`REMEDIATION.md` for full evidence and commit hashes.
