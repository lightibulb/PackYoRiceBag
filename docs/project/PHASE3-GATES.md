# Phase 3 gates

Two different kinds of gate. They must not be conflated.

## ENTRY GATE — D12 branch-level authorization (HARD)

**Phase 3 procurement/inventory work may not begin until this is approved.**

ADR-025 deferred branch-scoped authorization. Organization-level authorization is
not branch-level security; `branch_id` filters in read APIs are not security
boundaries.

An **approved** architecture must cover all seven areas:

1. Branch membership and assignment.
2. Server-validated active branch context.
3. Deny-by-default branch permission evaluation.
4. Query enforcement for every read and write, bounded by the authorized branch set.
5. System operations and privileged workflows.
6. Migration strategy preserving existing authority without silent widening.
7. Cross-branch isolation tests, including nested resources and direct handler
   invocation.

Rejected shortcuts: endpoint-only checks; treating an org-wide grant as branch
authority; declaring the gate met because organization isolation tests pass.

Status: **OPEN**. A proposal is not an approval. ADR-029 B1–B5 branch schema
and config-scope implementation exists, but ADR-029 remains **Proposed** and
procurement/inventory branch-scoped grant adoption is deferred (ADR-029 §5/B3);
owner acceptance is still required before the hard entry gate is closed.
On 2026-12-30 the owner recorded a practical **single-branch posture** for the
initial deployment: organization-scoped permissions remain in force, the
Operations console warns when multiple active branches exist, and branch-scoped
grants must be implemented before multi-branch expansion. Branch create and
activate commands now enforce the single-active-branch posture transactionally
(`org.single_branch_posture`, `0cff68b`); direct database inserts remain a
schema-level escape hatch until ADR-029 or a migration-level constraint is
approved.

## FEATURE GATE — D10 abandoned-import expiration (WITHIN Phase 3)

**This is NOT an entry gate.** D10's implementation *is* Phase 3 work, so
requiring it before Phase 3 would be circular. The previous wording was wrong
and is corrected here.

- The 90-day abandonment window is **owner-approved policy**.
- Its implementation is **scheduled inside Phase 3**.
- It must be completed and verified **before any Phase 3 feature is enabled that
  relies on automatic abandonment expiry**.
- **Status: IMPLEMENTED — 90-day policy owner-approved 2026-12-16; implementation
  verified by the Phase 3 final audit; production scheduling remains an
  operational dependency.** Systemd timer templates
  (`deploy/systemd/pyrb-retention.*`) and the audit-heartbeat CLI/Operations
  console are available; installing the timer and recording a fresh heartbeat
  remain operator actions.
  Migration `0035_mdm_import_expiration.py` adds the explicit terminal `expired`
  job state and legal transitions; the existing daily retention operation
  expires abandoned `uploaded`/`preview_ready` jobs after the fixed 90-day
  window under the parent-job lock, records same-transaction audit, and removes
  raw payload bytes only (pending rows transition to `failed` with
  `mdm.import_payload_expired`; job/row/audit history is preserved). Fresh and
  populated migration tests plus integration/concurrency coverage are in CI.

Phase 3 delivery requirements for D10:

1. An explicit terminal `expired` job transition — a real lifecycle state.
2. Auditable expiration in the same transaction as the transition.
3. Lifecycle-safe concurrency using the established lock order.
4. Preservation of `ImportJob`, `ImportRow` and audit metadata; raw payload
   bytes are removed (pending rows change to `failed` with
   `mdm.import_payload_expired`, preserving job/row/audit history).
5. A forward-only migration tested on fresh **and** populated databases.

## Not a Phase 3 gate

**D11 production ingress verification** is a deployment action. It does not block
Phase 3 design or entry, but production body-size protection remains **unverified**
until `scripts/verify_ingress_limit.py` exits **0** against the deployed https
endpoint. Exit 2 (application-only 413 with platform.request_body_too_large,
or loopback 413) does not close it. Deployment artifacts are complete
(`Dockerfile`, `docker-compose.yml`, `deploy/Caddyfile`, worker entry, and
`docs/guides/deployment.md` with the exact operator command/output); live
verification remains pending actual deployment.

## P3.1 procurement (2026-12-21)

P3.1 is implemented as the procurement commitment layer (contracts and purchase
orders) with migration **0036**. It intentionally stops at commercial
commitments: no gate entry, weighbridge, receipts, inventory, quality deduction,
payments or accounting postings. Verification status is **CI-GREEN; independent
owner review pending.** CI run `50853866212` on `dfb510e` passed Python
3.12/3.14 + PostgreSQL 17 (527 unit/architecture, 446 integration/db, 63
concurrency, 5 legacy-upgrade, 1031/1031 marker-union, 0 skipped). See
`backend/src/pyrb/modules/procurement/README.md` and `REMEDIATION.md`.

## P3.2 gate entry and weighbridge operations (2026-12-22)

P3.2 is implemented on top of P3.1 with migration **0037**. It adds the physical
weighing foundation without crossing into P3.3/P3.4 scope: gate entries establish
visits, weighment events establish measurements, and finalized tickets establish
physical net load. None of these establishes quality acceptance, payable quantity,
or inventory ownership.

**Migration 0037** (`0037_procurement_gate_entry_weighbridge.py`) creates four
tables in schema `procurement`:
- `weighbridge_station` — org+branch, unique org code, name, active flag.
- `gate_entry` — org+branch, `GE-YYYY-NNNNNN`, vehicle display + normalized
  registration, optional transporter/supplier/contract/PO/line/product/variant,
  status `registered`/`weighing`/`weighment_completed`/`departed`/`cancelled`,
  partial unique active vehicle per org+branch.
- `weighbridge_ticket` — org+branch, `WT-YYYY-NNNNNN`, one non-voided ticket per
  gate entry, station, replacement link, finalized loaded/empty/net canonical
  results, void metadata, partial unique active ticket per entry and one
  replacement per source.
- `weighment_event` — org+branch, ticket+gate entry+station, role `loaded`/`empty`,
  sequence per ticket, original `NUMERIC(18,3)` weight + snapshotted unit
  code/factor, canonical KG `NUMERIC(18,12)`, active flag, supersedes/self-FK +
  reweigh reason, partial unique active role per ticket.
- Circular ticket↔event FKs added via `ALTER TABLE` after creation; partial unique
  indexes enforce the visit/ticket/role invariants at the database level.
- `document_sequence` CHECK extended to allow `gate_entry` and `weighbridge_ticket`.

**Domain model / lifecycles:**
- Gate entry: `registered -> weighing -> weighment_completed -> departed`;
  `registered -> departed/cancelled`; `weighing -> departed`;
  `weighment_completed -> weighing` (controlled void/replacement path).
- Ticket: `open -> first_weighment_recorded -> ready_for_finalization ->
  finalized`; any non-voided state -> `voided`. Reweigh is pre-finalization only.
- Measurement: active role per ticket; reweigh supersedes (deactivates) the prior
  active event and links `supersedes_event_id` + reason; original measurements are
  never overwritten or deleted.
- Net load = loaded canonical − empty canonical, exact Decimal at scale 12, unit
  factor snapshotted at measurement time so later unit-config changes cannot alter
  historical results.

**Verification status:** **CI-GREEN; independent owner review pending.** CI run
`51025806405` on commit `4746ef7` passed Python 3.12/3.14 + PostgreSQL 17:
542 unit/architecture, 478 integration/db, 75 concurrency, 5 legacy-upgrade,
marker-union gate 1090/1090 executed, 0 skipped/xfailed (format, lint, mypy,
import-linter, bandit, dependency audit, least-privilege role probe,
fresh/mid-revision/populated migrations, OpenAPI export all passed).
Measurements, reweighs, and finalization are refused after visit departure or
cancellation; voiding a finalized on-site ticket returns the gate to `weighing`
for replacement. Documented boundaries: no quality deduction engine, no purchase
receipt/inventory movement, no accounting/settlement, no hardware integration
(ANPR/RFID/GPS), no workflow engine, no fleet management. P3.3/P3.4 integration
boundaries documented in `backend/src/pyrb/modules/procurement/README.md`.

See `backend/src/pyrb/modules/procurement/README.md` for the full domain/lifecycle/
API contract, permission requirements, and P3.3/P3.4 handoff.


## P3.3 quality inspection and procurement deductions (2026-12-22)

P3.3 is implemented on top of P3.1/P3.2 with migrations **0038**, **0039**,
and **0040** (quality tables, integrity guards/designation reason, and
reinspection active-inspection index correction). It converts finalized physical
weighing evidence into a deterministic, quality-adjusted commercial quantity
and an acceptance decision, without creating receipts, inventory, or payables.

- **Migration 0038** creates `quality_parameter`, `deduction_policy`,
  `quality_specification`, `quality_specification_requirement`,
  `quality_inspection`, `quality_sample`, `quality_observation`,
  `quality_evaluation`, `quality_evaluation_deduction`, and `quality_decision`
  in schema `procurement`; extends `document_sequence` with
  `quality_inspection` (`QI-YYYY-NNNNNN`); seeds 12 organization-scoped
  capabilities (registry total 119). Partial unique indexes enforce one active
  (non-terminal) inspection per ticket, one non-voided reinspection per source,
  one active observation per sample+parameter, one evaluation decision per
  inspection, and one authoritative decision per ticket.
- **Verification status:** **CI-GREEN after verification remediation;
  independent owner review pending.** CI run `51163424450` on commit `92baaae`
  passed Python 3.12 and 3.14 / PostgreSQL 17: 567 unit/architecture, 519
  integration/db, 90 concurrency, 5 legacy-upgrade, marker-union gate 1171/1171
  executed, 0 skipped/xfailed (format, lint, mypy, import-linter, bandit,
  dependency audit, least-privilege role probe, fresh/mid-revision/populated
  migrations, OpenAPI export all passed). Migration 0039 adds database
  immutability/append-only triggers and designation reason; 0040 fixes the
  pre-finalization reinspection unique-index predicate. Documented boundaries:
  percentage-point bounded quality model; packaging evidence fails closed with
  422; inherited P1.2 no-SoD rule; quality tables are owned by the existing
  `procurement` module/schema (no separate `weighqc` module in this repository);
  branch grant provisioning deferred (ADR-029 / D12 B3); pre-handler auth
  denials are platform audit events; no P3.4 receiving/P3.5
  settlement/inventory/accounting.
- See `backend/src/pyrb/modules/procurement/README.md` for full model,
  policy formulas, lifecycles, concurrency, API, audit, and P3.4/P3.5 handoff.


## P3.4 paddy receiving and purchase receipts (2026-12-23)

P3.4 is implemented on top of P3.1/P3.2/P3.3 with migrations **0041-0043**
(`0041_procurement_purchase_receiving.py`,
`0042_procurement_receipt_gate_uniqueness.py`,
`0043_procurement_inventory_consistency_guards.py`). It converts eligible procurement
commitments, finalized weighbridge evidence, and authoritative accepted quality
decisions into an immutable purchase receipt and authoritative physical
inventory movement, preserving quality-adjusted commercial quantity separately.

- **Migration 0041** creates schema `inventory` with `lot`,
  `stock_transaction`, `stock_movement`, and `stock_balance` (minimal approved
  ADR-007/P0.3 D6 receiving subset), creates
  `procurement.purchase_receipt`, extends `document_sequence` with
  `purchase_receipt` (`PR-YYYY-NNNNNN`), seeds 6 organization-scoped
  capabilities (registry total 125), and adds immutability/append-only triggers,
  composite tenant/branch FKs, quantity/status checks, active-source partial
  unique indexes, inventory source-movement uniqueness, and `NULLS NOT DISTINCT`
  stock-balance key uniqueness.
- **Lifecycle:** `draft -> posted`, `draft -> cancelled`, `posted -> reversed`.
  Posting revalidates finalized/non-voided ticket, finalized authoritative
  accepted/conditionally-accepted quality decision, commitment
  status/supplier/product/branch, explicit active destination warehouse/location,
  and remaining commitment quantity/tolerance under locks. One lot per posted
  receipt; physical net load posts to inventory; quality-adjusted commercial
  quantity and policy/deduction snapshot remain distinct. Reversal creates a
  compensating movement and refuses insufficient/reserved inventory. One active
  receipt per ticket/decision prevents duplicate receiving; multiple deliveries
  against a commitment are tracked live.
- **Concurrency/idempotency:** lock order receipt → gate → ticket → inspection
  → decision → PO → contract allocation advisory → contract → inventory
  balance; idempotency keys for create/post/cancel/reverse; PostgreSQL
  concurrency tests cover concurrent post, idempotent retry, concurrent create,
  last-remaining commitment consumption, concurrent reversal, and post-vs-ticket
  void. Rollback tests cover post-audit and reverse-audit failure boundaries.
- **Verification remediation (2026-12-23):** active receipt per gate (0042),
  destination/branch and owner/custody DB guards (0043), gate product
  revalidation, draft date contract-window validation, commitment cancellation
  guards, receipt lot/movement trace + reverse filters, computed source-evidence
  validity, inventory ledger verify/rebuild services, and expanded
  integration/concurrency tests added. **CI status: GREEN** — run `51273931076`
  on commit `032eb5f` passed Python 3.12 and 3.14 / PostgreSQL 17: 584
  unit/architecture, 547 integration/db, 99 concurrency, 5 legacy-upgrade,
  marker-union gate 1225/1225 executed, 0 skipped/xfailed. Independent owner
  review/acceptance remains pending.
- Documented boundaries: inventory is the minimal receiving/reversal subset only
  (no issues/transfers/reservations/counts/adjustments/production/valuation);
  partial receipt of one physical load is unsupported; PO line limit is strict
  ordered quantity converted by snapshot factor while contract line uses the
  approved P3.1 tolerance; P3.4 uses `stage_code='paddy'` and
  `condition_code='unrestricted'`; branch grant provisioning deferred (ADR-029);
  no P3.5 settlement/payment/AP/GL/tax.
- See `backend/src/pyrb/modules/procurement/README.md` and
  `backend/src/pyrb/modules/inventory/README.md` for full contracts.


## P3.5 procurement reconciliation and settlement preparation (2026-12-23)

P3.5 is implemented on top of P3.1-P3.4 with migrations **0044-0052**
(`0044_procurement_reconciliation_settlement.py`,
`0045_procurement_reconciliation_scope_uniqueness.py`,
`0046_procurement_discrepancy_resolution_guard.py`,
`0047_procurement_reconciliation_integrity_guards.py`,
`0048_procurement_remove_currency_mismatch_category.py`,
`0049_procurement_weighbridge_immutability_guards.py`,
`0050_procurement_reconciliation_guard_fixes.py`,
`0051_procurement_branch_reference_fks.py`,
`0052_procurement_backfill_discrepancy_value_kind.py`). It reconciles one
commitment scope (purchase order, or direct contract receipts) against posted
P3.4 receipts, preserves physical/inventory/commercial quantities separately,
applies P3.1 pricing snapshots and P3.3 quality-adjusted quantities exactly once,
surfaces discrepancies, preserves immutable calculation snapshots, gates
approval on no open blocking discrepancies and current source evidence, and
prepares idempotent proposed settlement obligations without payment execution.

- **Migration 0044** creates `reconciliation`, `reconciliation_calculation`,
  `reconciliation_line`, `reconciliation_receipt`, `reconciliation_adjustment`,
  `reconciliation_discrepancy`, and `settlement_preparation`, extends
  `document_sequence` with `reconciliation`/`settlement_preparation`, seeds 10
  organization-scoped capabilities (registry total 135), and adds immutability/
  lifecycle guards. **Migration 0045** splits per-scope live and approved
  uniqueness so an approved reconciliation can be superseded by a new draft
  while preserving the prior approved snapshot.
- **Final-audit remediation (2026-12-27):** 0049 adds P3.2 weighbridge
  immutability triggers, 0050 closes P3.5 approval/discrepancy DB guard gaps,
  0051 adds branch-scoped composite FKs/line guards, and 0052 backfills
  discrepancy `value_kind`; final audited code CI run `52126102930` on `7d09746`
  passed 617/582/111/8, marker-union 1305/1305, 0 skipped. Full findings and
  operational blockers are in `REMEDIATION.md` and
  `docs/phase-3/PHASE_3_AUDIT_REPORT.md`; verdict remains **NOT READY** pending
  D11/backup-scheduling-monitoring/D12 owner gates.
- **Verification status:** **CI-GREEN after verification remediation;
  independent owner review pending.** Eight verification findings P3.5-V1..V8
  fixed separately (upstream-correction guard, audit enrichment, line
  discrepancy summary, DB consistency guards + typed discrepancy values,
  contract summary, supplier drill-down refs/approved breakdown, coverage +
  unsupported category removal, tax future-requirement docs). CI run
  `51382650400` on commit `82ddbe6` passed Python 3.12 and 3.14 / PostgreSQL
  17: 608 unit/architecture, 565 integration/db, 108 concurrency, 5
  legacy-upgrade, marker-union gate 1276/1276 executed, 0 skipped/xfailed
  (format, lint, mypy, import-linter, bandit, dependency audit, least-privilege
  role probe, fresh/downgrade/upgrade/mid-revision/populated migrations, schema
  parity, and OpenAPI export all passed).
- **Boundaries:** no payment execution, bank/cash disbursement, vouchers, AP
  ledger, GL/journal, tax/withholding execution, supplier balance settlement,
  inventory valuation/production/sales, or Phase 4. No invented tax or
  additional adjustment rules; only pinned P3.3 deduction snapshots apply.
  Tax handling (data snapshots, withholding classification/rates, filing, and
  remittance) is recorded as a future accounting/tax integration requirement;
  no tax amount is inferred or subtracted from supplier payable. Branch-level
  grant provisioning deferred (ADR-029 / D12 B3).
