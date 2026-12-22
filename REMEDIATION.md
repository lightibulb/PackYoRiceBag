# REMEDIATION.md — P3.1 Procurement Contracts & Purchase Orders

## Inspection record (before implementation)

- Date: 2026-12-21
- Branch / starting commit: `main` / `bab2816`
- Working tree: unrelated pre-existing changes preserved (`M .gate-logs/*`,
  `M .gitignore`, untracked `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`,
  `vulns.md`). Nothing unrelated will be staged or committed.
- Migration head inspected: **0035** (`0035_mdm_import_expiration.py`), single
  linear history. No procurement tables, models, routes, permissions, or audit
  actions exist yet (grep confirmed only conceptual docs).

### Documents inspected
- `AGENTS.md`, `PROMPT.md`
- `README.md`, `docs/project/STATUS.md`, `HANDOFF.md`, `OPEN-ISSUES.md`,
  `PHASE2-DECISIONS.md`, `PHASE3-GATES.md`
- P0.1: `05-bounded-contexts.md`, `06-domain-model.md`,
  `adr/ADR-009`, `ADR-010`, `ADR-014`
- P0.2: `04-backend-structure.md`, `06-dependency-matrix.md`,
  `07-shared-code-policy.md`, `08-naming-coding-standards.md`,
  `09-domain-logic-placement.md`, `10-errors-observability.md`
- P0.3: `03-logical-organization.md`, `04-types-naming.md`,
  `05-integrity-relationships.md`, `09-transactions-concurrency.md`,
  `10-org-isolation.md`, `11-sqlalchemy-conventions.md`,
  `12-alembic-framework.md`, `14-audit-retention.md`
- ADR-019, ADR-021, ADR-022, ADR-023, ADR-026, ADR-028, ADR-029
- Code inspected: `main.py`, `permission_registry.py`, `platform/errors.py`,
  `platform/audit/{catalogue,context,service}.py`, `platform/web/errors.py`,
  `modules/{iam,org,mdm,fiscal,config}` models/commands/queries/routes/facades,
  migration 0025/0033/0035, architecture tests, conftest fixtures.

### Existing components to reuse
- P1.1/P1.2: session cookie + CSRF header, `AuthorizationContext`,
  `require_permission`, `require_active_organization`, org-scoped role/grant
  resolution, org_admin bootstrap (auto-attaches every non-platform permission).
- P1.3: `org.organization` / `org.branch`; branch composite FK
  `(organization_id, branch_id) -> org.branch(organization_id, id)`;
  `org.get_branch` facade DTO.
- P1.4: `AuditRecorder.record` same-transaction audit; central
  `platform.audit.catalogue` actions; `CATEGORY_BUSINESS`.
- P1.5/ADR-023: `org.default_currency` is a display/default setting; no new
  currency subsystem. Fiscal open-period policy exists but is for postings;
  P3.1 does not post ledgers.
- P2.1: `mdm.party` + `mdm.party_role` (`supplier` role), facades `get_party`,
  `has_active_role`; statuses active/inactive; no delete.
- P2.2: `mdm.product` (`product_type='goods'`) and optional `product_variant`;
  facades `get_product`, `get_variant`.
- P2.3: `mdm.unit_of_measure` exact `factor_to_canonical NUMERIC(24,12)`,
  `dimension_code`; `UnitView` facade; conversion math Decimal context 28,
  one final quantize scale 12 HALF_EVEN. Known gap: later modules MUST
  snapshot unit factor + code at commitment time (P0.3 D14).
- P0.3 D4 precision: quantities `NUMERIC(18,3)`, unit prices/rates
  `NUMERIC(18,6)`, money `NUMERIC(18,2)`, Decimal never float, final money
  rounding HALF_EVEN, pre-round trace retained.
- UUIDv7 `pyrb.platform.ids.uuid7`; org-scoped composite FKs; CHECK constraints;
  migration raw SQL with frozen permission literals; `assert_migration_shape`.

### Architectural constraints identified
- New module must be `pyrb.modules.procurement` (full profile: domain,
  application, infrastructure, api), schema `procurement`, with lazy facades
  (`pyrb.modules.procurement`, `.api`) per ADR-026.
- Cross-module imports only facades; no foreign infrastructure. `mdm` needs
  `get_variant` exported for optional variant validation.
- Domain must stay pure (no SQLAlchemy/FastAPI/infrastructure/application/api);
  add import-linter contract. Register module in composition roots
  (`alembic/env.py`, `main.py`, `permission_registry.py`, architecture tests).
- Transaction ownership: only `procurement/application/commands/*` may commit;
  handlers own transaction, repos never commit. Same-transaction audit staged
  without flush. No print in runtime code.
- All routes need an explicit `require_permission` guard; route handlers stay
  thin and import only application/api, never infrastructure.
- Migration 0036 follows 0035; raw SQL assigned constants, lines <=100,
  no implicit concatenation, no runtime permission imports; seed frozen
  permission literals; no new dependency.
- Existing project idempotency convention: state-transition commands are
  idempotent no-ops with no duplicate audit; unique business references.
  No `platform.idempotency_record` table exists. For create commands P3.1 adds a
  small procurement-scoped `Idempotency-Key` support (optional header) plus
  organization-scoped unique `external_ref`; unchanged payload replay returns the
  same document, differing payload returns 409.

### Proposed P3.1 domain model
- `procurement.contract`: header with org, branch, supplier party, contract
  number, dates, currency, status (`draft`,`pending_approval`,`approved`,
  `closed`,`cancelled`), terms (delivery/payment/commercial free text), notes,
  external ref, revision, optimistic `version`, totals and approval/cancel/close
  metadata.
- `procurement.contract_line`: stable line id, unique line number, product and
  optional variant, contracted quantity, unit + snapshotted code/factor,
  price basis quantity/unit + snapshotted code/factor, dimension, unit price,
  optional tolerance percent, optional delivery window, commercial notes,
  server-calculated line amount + calculation trace JSON.
- `procurement.contract_revision`: immutable JSON snapshot per approved revision
  (header + lines + approval metadata), reason, actor, timestamp, unique
  (contract, revision_no). Approval creates revision 1; explicit amendment
  creates revision N+1 after checking allocation.
- `procurement.purchase_order`: header with org, branch, supplier, optional
  contract, order number, order/expected-delivery dates/window, currency,
  status (`draft`,`pending_approval`,`approved`,`issued`,`cancelled`), terms,
  notes, external ref, optimistic version, total, approval/cancel metadata.
- `procurement.purchase_order_line`: stable line id, unique line number,
  product/optional variant, optional contract line, ordered quantity, unit and
  price-basis snapshots, unit price, expected delivery, notes, line amount and
  calculation trace.
- `procurement.document_sequence`: atomic per-org/document-type/year counter
  (`INSERT ... ON CONFLICT DO UPDATE ... RETURNING`) for `PC-YYYY-NNNNNN` /
  `PO-YYYY-NNNNNN`; never MAX+1; transaction rollback returns the number;
  cancelled numbers are never reused.
- `procurement.idempotency_record`: unique (organization, operation, key),
  request hash, resource id; creation commands only.

### Lifecycle / allocation decisions
- Contract: draft -> pending_approval -> approved -> closed; cancel from
  draft/pending/approved (approved cancel rejected while non-cancelled POs
  consume it). Approved header/lines are not directly editable; amend is the
  only mutation, preserving revisions and rejecting quantity reductions below
  already allocated quantities. Approved and pending documents are read-only
  except explicit transitions/amend.
- Purchase order: draft -> pending_approval -> approved -> issued; cancel from
  any non-cancelled state. Only `approved` and `issued` consume contract
  allocation; drafts/pending reserve nothing; cancellation releases allocation
  because consuming statuses are recomputed from live rows (no separate
  mutable counter).
- Allocation is computed from live approved/issued PO lines converted to the
  contract line unit using snapshotted factors; contract row is locked with a
  transaction advisory lock + FOR UPDATE during PO approve/cancel and contract
  amend; over-allocation fails 409. Optional `quantity_tolerance_percent` is an
  explicit approved tolerance; null/0 means none.
- Delivery schedule is represented by contract-line window and PO expected
  delivery date/window; no separate scheduling subsystem in P3.1.
- Actual quality deduction/katoti/karda and physical receipts remain out of
  scope; no received/accepted/payable quantities are created.

### Ambiguities requiring owner decision (documented, not silently invented)
1. **Branch-scoped authorization adoption.** ADR-029 declares future
   procurement branch-scoped, but D12's implementation has no branch
   assignment/grant API; org_admin grants are org-scoped and org grants never
   satisfy branch scope. Implementing strict branch-scoped procurement routes
   now would lock out default org_admin identities. P3.1 therefore keeps
   permissions organization-scoped, requires a branch_id on every document,
   validates branch belongs to org/is active via org facade + composite FK, and
   records this as a deferred branch-scoped hardening item (same boundary as
   org warehouse management in D12 B3). No cross-organization access is
   possible; cross-branch isolation for same-org users requires the future
   branch-grant provisioning workflow.
2. **Creator/approver separation.** Existing P1.2 has distinct permissions
   (create vs approve) but no rule forbidding self-approval when one identity
   holds both capabilities. P3.1 enforces distinct capabilities and documents
   that the same actor may approve if granted approve; no elaborate approval
   engine introduced.
3. **Fiscal-period coupling.** Existing open-period policy is for financial
   postings; P3.1 commercial commitments are not ledger postings and do not
   require a fiscal period. This keeps commitments usable before accounting
   integration; P3.5 posting boundary will enforce period policy when postings
   are introduced.
4. **Historical conversion strategy.** Snapshot unit code/id, dimension, and
   `factor_to_canonical` on every contract/PO line at creation/approval (P0.3 D14
   known gap); later unit factor changes cannot alter historical commitments.
   Universal dimension conversion is used; product-specific packaging bridge
   conversions are not applied automatically in P3.1 (documented limitation;
   P2.3 universal `factor_to_canonical` + dimension compatibility governs).
5. **Product eligibility.** Procurement lines require active `mdm.product` with
   `product_type='goods'`; service products are not procurement-eligible in
   P3.1.

### Existing defects that could block P3.1
- None known in P1/P2. DB/integration/concurrency results are CI-authoritative
  here because this Termux authoring device lacks PostgreSQL, `argon2`, and
  `psycopg`. Docker/real ingress verification (D11) remains unrelated and OPEN.
- Branch-scoped grant provisioning gap documented above; not changed outside
  P3.1 scope.

## Implementation record (2026-12-21)

Status: **IMPLEMENTED — CI green; independent owner review pending.** Not
independently accepted.

### A. Implementation summary
- Features: procurement contracts + lines + immutable approved revision
  snapshots; purchase orders + lines (standalone or contract-linked); explicit
  draft -> pending_approval -> approved -> closed/issued/cancelled lifecycles;
  controlled amendments; concurrency-safe commercial allocation; atomic
  document numbering; optional create idempotency; permission-controlled APIs;
  same-transaction audit.
- Architecture: new full-profile `procurement` module with lazy facades and a
  domain-purity import-linter contract; composition-root router/Alembic
  registration; no new dependencies or infrastructure.
- Reused: IAM session/CSRF/authorization/org-admin bootstrap, org branch
  validation, MDM party/supplier/product/variant/UoM facades, audit catalogue
  and recorder, UUIDv7, Alembic raw-SQL migration conventions.
- Deviations/limits: see "Ambiguities" above (org-scoped permissions with
  validated branch_id; same-actor approval allowed when both capabilities held;
  no fiscal-period coupling; universal unit snapshot conversion only; goods
  products only). No receipts/inventory/quality/weighbridge/payments/postings.

### B. Database
- Migration: `0036_procurement_contracts_purchase_orders.py`, down_revision
  `0035`. New schema `procurement` with `contract`, `contract_line`,
  `contract_revision`, `purchase_order`, `purchase_order_line`,
  `document_sequence`, `idempotency_record`.
- Constraints: PK/FK/unique/check names pinned to ORM metadata; org-scoped
  composite FKs for contract/PO parents, supplier, product/variant, units and
  branch; positive quantity/price/factor/amount checks; date-window checks;
  partial unique external-ref indexes; revision/sequence uniqueness.
- Indexes: foreign-key/status/date/filter indexes, partial external-ref unique
  indexes, idempotency (org, operation) index. No triggers added.
- Upgrade test results: not executable locally (no PostgreSQL); CI matrix is
  authoritative. `scripts/assert_migration_shape.py` passes for 0036.

### C. Business rules
- Contracts: draft-only direct edits; submit requires lines and active
  references; approve (distinct capability) records revision 1; approved
  changes only via amend with required reason and revision snapshot; reducing a
  line below consumed allocation is rejected; close/cancel are explicit;
  approved contracts with consuming POs cannot be cancelled.
- Purchase orders: draft-only direct edits; submit validates refs/contract
  window; approve consumes allocation under advisory+row lock; issue is a
  distinct transition; cancel from any non-cancelled state releases allocation;
  repeated transitions are no-ops without duplicate audit.
- Allocation: derived live from `approved`/`issued` PO lines converted to the
  contract-line unit via snapshotted factors; no mutable counter. Optional
  `quantity_tolerance_percent` is the only explicit tolerance.
- Calculations: Decimal context 28, no intermediate quantize, final money
  ROUND_HALF_EVEN 2dp; amounts/totals server side; calculation trace persisted;
  unit code/id/factor snapshots preserve history.
- Historical integrity: approved revision JSON snapshots; source unit factors and
  PO terms are never rewritten by later master-data changes; existing POs are
  untouched by contract amendments.

### D. APIs
- Prefix `/api/v1/procurement` with `org_id` + session cookie/CSRF.
- Contracts: create/list/detail/update; draft line add/update/delete;
  submit/approve/amend/cancel/close. Purchase orders: create/list/detail/update;
  draft line add/update/delete; submit/approve/issue/cancel.
- Permissions: 15 `procurement:contracts.*` / `procurement:purchase_orders.*`
  codes seeded by 0036; org_admin receives them through the non-platform
  prefix. Create/approve are distinct capabilities.
- Errors: RFC 9457 problem documents with `procurement.*` codes (404 foreign/
  missing, 422 eligibility/unit/quantity/price, 409 transition/allocation/
  version/duplicate/idempotency/contract-in-use). Optional `Idempotency-Key`
  replays same create payload; differing payload returns 409.

### E. Verification (actual commands run)
- `cd backend && python -m ruff format --check src tests` -> 384 files formatted.
- `cd backend && python -m ruff check src tests` -> all checks passed.
- `cd backend && python -m compileall -q src tests` -> passed.
- `cd backend && python -m pytest tests/unit tests/architecture -q` ->
  **527 passed, 1 warning**.
- `python scripts/assert_migration_shape.py ...0036... --body ...` -> passed.
- `mypy` -> only the documented local argon2-absence cascade (5 errors in
  `iam/application/auth_service.py`); no procurement errors.
- NOT RUN locally: integration/db/concurrency/legacy-upgrade/migration on real
  PostgreSQL (PostgreSQL, argon2 and psycopg are unavailable in Termux). CI is
  authoritative.
- CI run `50853866212` on push head `dfb510e` (implementation `be5aaf3` +
  provisioning/head-test fix) — **SUCCESS** on Python 3.12 and 3.14 /
  PostgreSQL 17:
  - unit/architecture: 527 passed
  - integration/db: 446 passed
  - concurrency: 63 passed
  - populated legacy upgrade: 5 passed
  - final marker-union gate: 1031 executed, 1031 collected, 0 skipped/xfailed
  - format, lint, mypy, import-linter, Bandit, dependency audit all passed.
- The first run (`50852296132`) correctly failed integration: `pyrb_app` lacked
  procurement schema/table privileges, and two D10 migration tests hardcoded
  head 0035. Fixed in `dfb510e`; the rerun above is the authoritative evidence.

### F. Changed files
- New: `backend/src/pyrb/modules/procurement/**`,
  `backend/alembic/versions/0036_procurement_contracts_purchase_orders.py`,
  `backend/tests/unit/procurement/test_procurement_rules.py`,
  `backend/tests/integration/procurement/test_procurement_contracts.py`,
  `backend/tests/concurrency/test_procurement_concurrency.py`.
- Wiring: `backend/src/pyrb/main.py`, `permission_registry.py`,
  `platform/audit/catalogue.py`, `modules/mdm/__init__.py`,
  `backend/alembic/env.py`, `backend/.importlinter`.
- Tests: architecture commit ownership/docs/migration/module boundaries,
  permission registry, schema parity.
- Docs: procurement module README, `docs/guides/getting-started.md`,
  `docs/project/STATUS.md`, `OPEN-ISSUES.md`, `PHASE3-GATES.md`; this file.
- Unrelated pre-existing changes remain unstaged: `.gate-logs/*`, `.gitignore`,
  `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`, `vulns.md`.

### G. Remaining issues / limitations
- CI run `50853866212` passed for migration 0036 and the full suite on Python
  3.12/3.14 + PostgreSQL 17; evidence recorded above.
- Branch-scoped grant provisioning is not available, so strict ADR-029 branch
  authorization is deferred (org-scoped permissions + validated branch_id).
- No fiscal-period gate for commercial commitments (no ledger postings).
- Product packaging bridge conversions are not automatically applied; universal
  dimension factor snapshots govern.
- No job queue/scheduler; no receipt/quality/inventory/accounting integration.
- Independent owner review/acceptance is not claimed.

### H. Git state
- Starting commit: `bab2816`.
- Implementation commit: `be5aaf3` (pushed to `origin/main`).
- CI/head-test fix: `dfb510e` (pushed to `origin/main`; green CI run
  `50853866212`).
- Current branch: `main`.
- Remaining uncommitted changes at record time: this `REMEDIATION.md` update and
  the unrelated pre-existing files listed in F; no other product changes.

### I. Acceptance assessment
**READY FOR INDEPENDENT REVIEW.** CI run `50853866212` at `dfb510e` proves the
0036 migration, integration, concurrency, legacy/fresh migration, and
marker-union gate pass on Python 3.12/3.14 + PostgreSQL 17. Independent owner
review/acceptance is not claimed and remains required.

---

# REMEDIATION.md — P3.2 Gate Entry & Weighbridge Operations

## Inspection record (before implementation)

- Date: 2026-12-22
- Branch / starting commit: `main` / `4c1d333` (P3.1 evidence docs; implementation
  at `be5aaf3` + `dfb510e`).
- Migration head inspected: **0036**
  (`0036_procurement_contracts_purchase_orders.py`), single linear history.
- Permission registry: 95 capabilities (88 org-scoped, 7 platform-scoped);
  migration 0036 seeds 15 procurement capabilities.
- Working tree: unrelated pre-existing changes preserved (`M .gate-logs/*`,
  `M .gitignore`, untracked `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`).
  Nothing unrelated will be staged or committed.

### Documents inspected
- `AGENTS.md`, `PROMPT.md`, P3.1 record in this file.
- `docs/project/STATUS.md`, `OPEN-ISSUES.md`, `PHASE3-GATES.md`,
  `docs/guides/getting-started.md`, `modules/procurement/README.md`.
- P0.1: `05-bounded-contexts.md`, `06-domain-model.md`
  (`WEIGHBRIDGE_TICKET` is a physical-evidence aggregate referenced by future
  `PURCHASE_RECEIPT`; no weighbridge tables existed).
- ADR-019, ADR-026, ADR-028, ADR-029; P0.2/P0.3/P0.4 patterns reflected in the
  existing code and tests (migration shape, schema parity, transaction
  ownership, route guards, error contract, permission registry, audit catalogue).

### Existing components to reuse
- P1.1/P1.2: session + CSRF, `AuthorizationContext`, `require_permission`,
  `require_active_organization`, org_admin bootstrap auto-attaches all
  non-platform permissions.
- P1.3: `org.get_branch`; branch composite FK pattern
  `(organization_id, branch_id) -> org.branch(organization_id, id)`.
- P1.4: same-transaction `AuditRecorder` + central
  `platform.audit.catalogue` actions + `CATEGORY_BUSINESS`.
- P2.1: `mdm.get_party`, `has_active_role` (`supplier`/`transporter` roles).
- P2.2: `mdm.get_product`, `get_variant` (active goods product, optional active
  variant).
- P2.3: `mdm.get_unit` (`factor_to_canonical NUMERIC(24,12)`, `dimension_code`,
  active flag); mass canonical unit KG; Decimal context 28, one final quantize
  HALF_EVEN. Measurement events snapshot unit id/code/factor so later UoM updates
  cannot rewrite history.
- P3.1 infrastructure: `procurement.document_sequence` atomic upsert numbering
  (`INSERT ... ON CONFLICT DO UPDATE ... RETURNING`), `procurement.idempotency_record`
  org+operation scoped key/hash, `_parse_decimal` boolean/float rejection,
  `VersionConflictError`, lock-parent `FOR UPDATE` + `populate_existing=True`,
  advisory-lock precedent, frozen-literal permission seeding, migration raw-SQL
  assigned-constant style, `scripts/assert_migration_shape.py`.

### P3.1 integration points verified
- Commercial commitment ownership remains P3.1: `contract`, `contract_line`,
  `purchase_order`, `purchase_order_line`; consuming statuses are `approved` and
  `issued`; allocation is derived from live consuming PO lines.
- A gate entry may optionally reference one supplier party, one approved-or-active
  contract, one approved/issued purchase order, one PO line, and expected
  product/variant. Validation checks org, branch, supplier consistency, contract
  ↔ PO consistency, product ↔ PO/line consistency. Gate entries never create,
  approve, cancel, allocate, release, or fulfil commercial documents.
- Cancelled contract/PO after registration: historical association preserved;
  new associations/updates reject ineligible commitments; existing visit may
  continue physical weighing. P3.2 never mutates P3.1 allocation or totals.
- `procurement.document_sequence` CHECK only allows `contract` and
  `purchase_order`; migration 0037 must extend the allowed document types and the
  ORM CheckConstraint, and runtime grants must include the new tables.

### Proposed P3.2 domain model (new tables in schema `procurement`, migration 0037)
- `weighbridge_station`: org, branch, unique org code, name, `is_active`,
  created/updated actor+timestamps. Not a warehouse/inventory location; no
  hardware/calibration/capacity subsystem. Composite branch FK; ticket and
  measurement reference stations with org+branch composite FKs so cross-branch
  stations are rejected at DB level as well as in commands.
- `gate_entry`: one physical vehicle visit. Org, branch, generated number
  `GE-YYYY-NNNNNN`, vehicle registration display (preserved original trimmed
  text) + normalized comparison key, optional vehicle type, optional trailer
  display/normalized, optional supplier/contract/purchase_order/PO line/expected
  product/variant, optional entry purpose/remarks, arrival_at (server clock),
  departure_at, status, optimistic version, cancel metadata/actor/timestamps.
  Partial unique index on `(organization_id, branch_id,
  vehicle_registration_normalized)` where status not in (`departed`,`cancelled`)
  prevents conflicting simultaneous active visits in the operational branch;
  historical repeat visits remain allowed.
- `weighbridge_ticket`: one non-voided ticket per gate entry (partial unique
  index on `(organization_id, gate_entry_id) WHERE status <> 'voided'`). Org,
  branch, gate entry (composite org+branch FK), generated number
  `WT-YYYY-NNNNNN`, station (composite org+branch FK), status, optional
  `replaces_ticket_id` (unique partial; composite org FK to a voided ticket on
  the same gate entry), finalized result columns (loaded/empty event ids,
  loaded/empty/net canonical weights in kg, finalized_at/by), void metadata,
  version, timestamps/actors. Finalized result columns are nullable until
  finalization; CHECK enforces finalized/void required fields and positive
  ordered weights; finalized rows are never edited by ordinary updates.
- `weighment_event`: immutable measurement history. Org, branch, ticket,
  gate_entry, station, measurement_role (`loaded`/`empty`), sequence_no per
  ticket, weight_value `NUMERIC(18,3)` (original unit), unit_id, unit code +
  `factor_to_canonical NUMERIC(24,12)` snapshot, dimension `mass`,
  canonical_weight `NUMERIC(18,12)` in kg (context 28, quantize 12 HALF_EVEN),
  entry_source `'manual'`, measured_at/recorded_at server clock,
  recorded_by_id, `is_active` boolean, optional `supersedes_event_id` self-FK,
  optional `reweigh_reason` (required when superseding). Partial unique index on
  `(ticket_id, measurement_role) WHERE is_active` prevents two active readings
  per role; sequence unique per ticket. Superseding flips old `is_active=false`
  and inserts a linked replacement without altering old weight/unit/timestamps.
- `procurement.document_sequence` extended (0037) for `gate_entry` and
  `weighbridge_ticket`; `procurement.idempotency_record` reused for idempotent
  creates/measurements/reweigh/finalize/void/departure.

### Proposed lifecycle state machines
- Gate entry: `registered` -> `weighing` (ticket created) ->
  `weighment_completed` (ticket finalized) -> `departed`. `registered` ->
  `departed` (incomplete visit, no ticket) and `registered` -> `cancelled`
  (reason required, only before any ticket/measurement). `weighing` ->
  `departed` is allowed as an incomplete/abandoned visit; no further ordinary
  weighments or finalization after departure. Voiding a finalized ticket moves
  `weighment_completed` -> `weighing` only through the controlled void path,
  enabling a linked replacement ticket; this is the sole controlled re-open.
  Updates to metadata/procurement/vehicle fields are allowed only in
  `registered`; all transitions lock the gate-entry row.
- Ticket: `open` -> `first_weighment_recorded` (one active role) ->
  `ready_for_finalization` (both active roles) -> `finalized` (from ready only;
  requires loaded canonical > empty canonical; computes net = loaded - empty).
  Any non-voided state -> `voided` (reason required; preserves history and
  links replacement). Reweigh is allowed only before finalization, requires a
  reason, and replaces the active event for the same role. Ordinary measurement
  recording into an occupied active role returns a conflict; all ticket
  mutations lock the gate entry then ticket rows.

### Proposed transaction and concurrency strategy
- One handler = one transaction; only `application/commands/weighbridge*.py`
  commit; repositories never commit; audit staged in the same transaction.
- Fixed lock order: active org check (`FOR SHARE` via
  `require_active_organization`) -> gate entry `FOR UPDATE` (resolve from ticket
  first by read) -> ticket `FOR UPDATE` with `populate_existing=True`. All
  ticket mutations (measurement, reweigh, finalize, void, replacement creation)
  take the gate-entry lock first, so departure/finalization/reweigh/void races
  serialize; loser re-reads committed state and returns a coded 409 or
  idempotent no-op. No transaction-spanning retries are invented; clients
  refresh/retry after conflicts.
- Document numbers: per-org/type/year atomic upsert inside the same txn;
  rollback returns the number, gaps are not corruption, voided numbers never
  reused, internal UUID independent of display number.
- Idempotency: optional `Idempotency-Key` on creates, measurement, reweigh,
  finalize, void, departure. `(organization_id, operation, key)` unique with
  SHA-256 payload hash; same key+payload returns the original resource/result,
  differing payload returns 409; concurrent duplicate handled by unique
  constraint + post-conflict lookup. Repeated lifecycle commands without a key
  are idempotent no-ops with no duplicate audit (already finalized/voided/
  departed returns current state). No vehicle registration or weight alone is
  an idempotency key.
- Partial unique indexes plus composite org-scoped FKs back application checks
  (active vehicle visits, one non-voided ticket per entry, one active event per
  role, station branch consistency, org consistency for every reference).

### Architectural ambiguities and documented policies (no competing approved design found)
- Branch-scoped grant provisioning remains deferred (ADR-029), so permissions
  stay org-scoped and every command validates branch/reference ownership.
- At most one primary procurement association per visit is supported in P3.2;
  the API has singular fields and rejects contradictory supplier/contract/PO/
  product references. Multiple simultaneous commercial references per visit are
  a documented limitation for later reconciliation.
- Station physical-location reference, capacity, and calibration are omitted
  (not required by approved specs; no hardware/calibration subsystem).
- Cross-station weighing within the same branch is permitted (ticket station
  and measurement station must share org+branch); cross-branch is rejected.
- Manual measurements only; timestamps are server-recorded (no backdating or
  future-dated client timestamps); `measured_at = recorded_at` at command time.
- Reweigh before finalization only; finalized tickets use void + linked
  replacement, not revision. Voiding a finalized ticket is permitted in P3.2
  because no downstream receipt/inventory record exists yet; P3.3/P3.4 must
  reference only `finalized` tickets and detect voided/superseded tickets as
  documented in the handoff.
- Incomplete policy: departure is allowed from `registered`, `weighing`, or
  `weighment_completed`; no zero-weight or fabricated second measurement is
  created; incomplete visits are queryable as cancelled entries or departed
  entries without a non-voided finalized ticket.

### Existing defects that block P3.2
- None identified in P3.1 or platform code that blocks implementation. P3.1 has
  green CI evidence (`50853866212`) and no open blocking defect in this
  inspection. Local Termux cannot execute PostgreSQL/argon2/psycopg tests;
  PostgreSQL/migration/concurrency evidence must come from CI as before.
