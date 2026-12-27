# Phase 3 Acceptance Checklist

Audit date: 2026-12-27. Baseline commit: `a57a346` (branch `main`).
Final verification evidence is recorded in `REMEDIATION.md` and
`docs/phase-3/PHASE_3_AUDIT_REPORT.md`. A `PASS` requires the evidence cited
below; static configuration or green CI alone is not treated as production
acceptance.

## Functional correctness

- [PASS] Reconciliation creation, calculation, recalculation, approval,
  cancellation, and supersession transitions are implemented and covered.
  Evidence: `backend/tests/integration/procurement/test_reconciliations.py`,
  `backend/tests/unit/procurement/test_reconciliation_rules.py`; lifecycle bugs
  F-10/F-11 fixed in `9508ecc` and `8510c19`.
- [PASS] Discrepancy workflow blocks approval on open blocking discrepancies and
  upstream-correction types cannot be exception-resolved. Evidence:
  `test_price_mismatch_blocking_correction_recalculation_and_snapshot_preservation`,
  `test_source_evidence_invalid_after_quality_reinspection_blocks_approval`.
- [PASS] P3.5 missing/duplicate/malformed deduction evidence and unmatched
  receipt-line evidence now fail closed or persist as blocking discrepancies.
  Evidence: F-01..F-04, commits `ecc23e6`, `8543b86`, `9a5f373`, `819d877`.
- [PASS] P3.2 reweigh provenance is preserved; gate-entry identity/metadata is
  locked while a ticket is active; P3.3 cannot submit review before evaluation
  and preserves conditional-acceptance justification. Evidence: `8b33356`,
  `050a991`, `9508ecc`, `8510c19`.
- [FAIL] Contract reconciliation summary does not include posted P3.4 receipts
  that have no calculated reconciliation yet (F-25).
- [FAIL] Create idempotency lookup/validation ordering and unnormalized digest
  input remain open in P3.1/P3.2/P3.3 handlers (F-26).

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
  `test_quality_rules.py` Scenarios A-D.
- [PASS] Settlement preparation matches the approved calculation snapshot and
  never implies payment execution. Evidence:
  `test_reconciliation_happy_path_approval_settlement_and_supplier_summary`.
- [PASS] Canonical mass inputs are bounded to the `NUMERIC(18,12)` storage
  envelope (F-14, `bf6529e`).
- [PASS] Actual payment execution, AP ledger, GL, and tax are explicitly outside
  Phase 3 scope and are not implemented or represented as executed.

## Data integrity

- [PASS] P3.5 snapshot/lifecycle immutability, cross-table scope/amount guards,
  and discrepancy value typing are enforced and tested. Evidence: migration
  `0044`–`0048`; `test_database_immutability_and_constraint_guards`.
- [PASS] P3.4 receipt/inventory consistency and P3.3 quality integrity triggers
  remain in place and covered by integration tests.
- [FAIL] P3.2 `weighment_event` and finalized `weighbridge_ticket` results have no
  DB immutability trigger; runtime role can update historical measurements (F-20).
- [FAIL] Branch-scoped references on gate entries, quality inspections, purchase
  receipts, and inventory movements/balances lack composite organization+branch
  FKs (F-21).
- [FAIL] Direct SQL can approve a reconciliation pointing at a calculation from a
  different reconciliation, and 0046's guard does not block direct INSERT of a
  resolved upstream discrepancy (F-24).
- [NOT_VERIFIED] Runtime-role DB-guard proof for several P3.2–P3.5 triggers: the
  existing guard tests use `privileged_engine` for trigger probes (F-29).

## Transaction correctness

- [PASS] Multi-step handlers commit atomically with business audit/idempotency
  rows; rollback boundaries are tested for calculation, approval, settlement
  preparation, receipt posting/reversal, and quality finalization.
  Evidence: `test_rollback_boundaries_for_p3_5_operations`,
  `test_create_and_reverse_failure_boundaries_roll_back`.
- [PASS] Lock order is documented and applied consistently for reconciliation,
  receipts, gate/ticket/inspection/decision, PO, contract allocation advisory
  lock, contract, and inventory balance; duplicate-scope create race now maps to
  `procurement.reconciliation_duplicate` (F-07, `c8828c1`).

## Concurrency

- [PASS] Deterministic barrier-based PostgreSQL concurrency tests cover
  calculation, receipt reversal, quality supersession, contract amendment,
  discrepancy resolution, approval, settlement preparation, and idempotent
  create races; no timing-based sleeps were added in Phase 3. Evidence:
  `backend/tests/concurrency/test_procurement_*`.
- [FAIL] Quality evaluation does not take documented `FOR SHARE` locks on the
  specification/policy rows, so a concurrent retirement can race an evaluation
  (F-22).

## Migration safety

- [PASS] Fresh database upgrade/downgrade/upgrade chain, documented 0010
  mid-revision upgrade, populated 0010→head legacy upgrade, populated 0032/0034
  upgrade tests, schema parity, and OpenAPI export are in CI.
- [PASS] Migrations 0044–0048 are linear, preserve prior snapshots, and have
  shape/frozen-seed checks; Alembic metadata now imports all Phase 3 model
  modules (F-17, `8e9d902`).
- [FAIL] Populated upgrade coverage does not exercise 0042 duplicate gate-receipt
  repair, 0047 numeric discrepancy type backfill, or 0048 cleanup; populated
  downgrades fail on issued document numbers/permission grants (F-27, F-28).
- [BLOCKED] Production backup checkpoint, failed-migration recovery rehearsal,
  and restore runbook are absent/unrehearsed (F-31). Migration downgrade is not
  a production recovery strategy per policy.

## Test quality

- [PASS] 614 local unit/architecture tests passed with 0 skipped at the fixed
  tree; CI runs unit/architecture, integration/db, concurrency, legacy upgrade,
  least-privilege probe, and marker-union coverage gate; no skipped mandatory
  tests.
- [PASS] Existing domain tests use independent hand-calculated expected values,
  not the production calculation function.
- [FAIL] Several D10 retention concurrency tests contain conditional assertions
  that can pass without proving an outcome, and fiscal concurrency includes a
  sleep-based test (F-29).
- [FAIL] D11 artifact tests are substring checks only; no `docker compose
  config`, Dockerfile build, or Caddyfile validation exists in CI (F-29).
- [FAIL] Frozen-seed test omits migration 0033; permission-registry test checks
  only registry ⊆ seeded, not the reverse (F-29).

## Operational readiness

- [PASS] Deployment artifacts exist: non-root Dockerfile, private Compose
  topology, Caddy 1 MiB body limit, single uvicorn worker, trusted proxy IP,
  worker entrypoint, and exact D11 probe command.
- [PASS] Template placeholder secrets are rejected during provisioning (F-15,
  `803e407`); app healthcheck uses `/readyz` DB readiness (F-16, `aa4191e`);
  bootstrap password source documentation corrected (`9b71f87`).
- [BLOCKED] D11 live HTTPS ingress verification has not been executed against a
  deployed public endpoint (F-33).
- [BLOCKED] Backup/restore runbook and rehearsal are absent; monitoring,
  alerting, and `pg_stat_statements` provisioning are absent; D10/D1 retention
  scheduling is operator-dependent with no worker scheduler (F-30).
- [NOT_VERIFIED] Reporting role grants raw import payload/PII and default
  privileges weaken explicit least-privilege grants; needs separately
  authorized security review (F-34). Runtime image also installs development
  lockfile dependencies (F-34, accepted/unverified operational risk).

## Documentation

- [PASS] Audit report, acceptance checklist, module README, API examples, and
  remediation register are present and evidence-backed.
- [FAIL] D12 gate status is simultaneously OPEN (`PHASE3-GATES.md`,
  `PHASE2-DECISIONS.md`, ADR-029 Proposed) and CLOSED (`STATUS.md`), and
  procurement/inventory branch grant provisioning is explicitly deferred
  (F-19). D10 implementation wording/acceptance-status and CI evidence files
  also drift (F-35).

## Outstanding decisions

- [BLOCKED] D12/ADR-029 owner acceptance and procurement/inventory branch
  authorization adoption (F-19).
- [ACCEPTED] D10 owner-approved 90-day policy is recorded in
  `PHASE2-DECISIONS.md`; implementation is verified, but daily scheduling
  remains an operator cron responsibility (F-30).
- [BLOCKED] D11 production deployment/live ingress proof (F-33).
- [BLOCKED] Backup/restore rehearsal, monitoring/alerting, and production
  infrastructure confirmation (F-31/F-32).
- [BLOCKED] Separate security review of reporting-role grants and runtime image
  dependency surface (F-34).

## Checklist result

**Overall: FAIL / NOT READY** — mandatory gates for live ingress verification,
backup/recovery evidence, and explicit D12 gate disposition are not satisfied;
confirmed DB/migration/concurrency/reporting findings remain open. See
`docs/phase-3/PHASE_3_AUDIT_REPORT.md` for full finding evidence and
`REMEDIATION.md` for commit hashes and CI evidence.
