
# REMEDIATION.md — P3.2 Gate Entry & Weighbridge Operations — FINAL HANDOFF (A–K)

Implementation commit range on `main`/`origin/main`: `3470764` (domain layer +
migration 0037 + test infrastructure), `c78bbcf` (command handlers, DTOs,
queries, API), `2fd82be` (unit/integration/concurrency tests),
`88f9e60` (documentation), `8fee2a7` (ruff lint/format), `3784c70` (A–K
handoff report), `ea2b19a` (mypy type fixes), `15a0324` (integration fixes,
gate/ticket locking and departure guards), `8560081` (measurement flush before
active-role query), `cbf579b` (PO line test helper fix). Preceded by `bf6757b`
(P3.2 inspection report). Push status: pushed to `origin/main`
(`4c1d333` → `cbf579b`). CI run `50985119130` on `cbf579b`: **SUCCESS** on
Python 3.12 and 3.14 / PostgreSQL 17. Unrelated pre-existing working-tree
changes preserved and NOT committed: `.gate-logs/*`, `.gitignore`, untracked
`AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`, and unrelated modifications to
`alembic/versions/0030`/`0031` and several `scripts/*`.

---

## A. Repository inspection

Documents inspected:
- `PROMPT.md` (P3.2 sections incl. scenarios A–N, testing requirements,
  implementation discipline, definition of done, mandatory handoff A–K).
- `REMEDIATION.md` P3.1 record; P3.2 inspection report (`bf6757b`).
- `docs/project/{STATUS.md,OPEN-ISSUES.md,PHASE3-GATES.md}`,
  `docs/guides/getting-started.md`,
  `backend/src/pyrb/modules/procurement/README.md` (now rewritten for P3.1+P3.2).
- P0.1 bounded contexts / domain model; ADR-019, ADR-026, ADR-028, ADR-029;
  P0.2/P0.3/P0.4 patterns reflected in existing code/tests (migration shape,
  schema parity, transaction ownership, route guards, error contract,
  permission registry, audit catalogue).

Existing modules reused:
- P1.1/P1.2: session + CSRF, `AuthorizationContext`, `require_permission`,
  `require_active_organization`; org_admin bootstrap auto-attaches all
  non-platform permissions.
- P1.3: `org.get_branch`; branch composite FK pattern.
- P1.4: same-transaction `AuditRecorder` + central `platform.audit.catalogue`
  actions + `CATEGORY_BUSINESS`.
- P2.1: `mdm.get_party`, `has_active_role` (`supplier`/`transporter`).
- P2.2: `mdm.get_product`, `get_variant` (active goods product).
- P2.3: `mdm.get_unit` (`factor_to_canonical NUMERIC(24,12)`,
  `dimension_code`, active flag); mass canonical unit KG; snapshot strategy.
- P3.1 infrastructure: `procurement.document_sequence` atomic upsert
  numbering, `procurement.idempotency_record` org+operation key/hash,
  `VersionConflictError`, lock-parent `FOR UPDATE` +
  `populate_existing=True`, frozen-literal permission seeding, migration
  raw-SQL assigned-constant style, `scripts/assert_migration_shape.py`.

Architectural constraints respected: no relationships declared on ORM;
explicit loading only; org-scoped composite FKs binding child+parent in same
organization and branch (ADR-014); handlers own transactions, repositories
never commit; audit staged in caller's transaction; route layer thin (P0.2
D6); no floats/booleans for decimal fields; Decimal context 28, one final
quantize ROUND_HALF_EVEN; no P3.3/P3.4 functionality; no new dependencies;
no rewrite of applied migrations.

Discrepancies discovered: none blocking. Local Termux lacks PostgreSQL,
psycopg, argon2, Docker, ruff — DB/integration/concurrency/migration evidence
must come from CI (as with P3.1).

P3.1 integration findings: commercial commitment ownership remains P3.1;
gate entries never create/approve/cancel/allocate/release/fulfil commercial
documents; cancelled contract/PO after registration preserves historical
association; new associations/updates reject ineligible commitments; P3.2
never mutates P3.1 allocation or totals; `document_sequence` CHECK extended
for `gate_entry`/`weighbridge_ticket`; runtime grants include the 4 new tables.

---

## B. Implementation summary

Features implemented (P3.2, migration 0037, schema `procurement`):

Domain model (new tables):
- `weighbridge_station`: org+branch, unique org code, name, `is_active`,
  created/updated actor+timestamps. Not a warehouse/inventory location.
- `gate_entry`: one physical vehicle visit `GE-YYYY-NNNNNN`; vehicle
  registration display + normalized; optional vehicle type/trailer/
  transporter_party_id/supplier/contract/purchase_order/PO line/expected
  product/variant; entry purpose/remarks; statuses
  `registered`/`weighing`/`weighment_completed`/`departed`/`cancelled`;
  arrival/departure/cancellation metadata; optimistic `version`.
  Partial unique active vehicle per org+branch.
- `weighbridge_ticket`: `WT-YYYY-NNNNNN`; one non-voided ticket per gate entry;
  station; optional `replaces_ticket_id` (one replacement per source);
  finalized loaded/empty/net canonical results; void metadata; `version`.
- `weighment_event`: immutable measurement history; role `loaded`/`empty`;
  sequence per ticket; original `NUMERIC(18,3)` weight + snapshotted unit
  code/factor; canonical KG `NUMERIC(18,12)`; `entry_source='manual'`;
  `is_active`; `supersedes_event_id` self-FK + `reweigh_reason`; partial
  unique active role per ticket.
- Circular ticket↔event FKs added via `ALTER TABLE` after creation. Partial
  unique indexes enforce visit/ticket/role invariants at DB level.

Gate-entry lifecycle: `registered -> weighing -> weighment_completed ->
departed`; `registered -> departed/cancelled`; `weighing -> departed`;
`weighment_completed -> weighing` only via controlled void/replacement path.
Ticket lifecycle: `open -> first_weighment_recorded -> ready_for_finalization
-> finalized`; any non-voided state -> `voided`; reweigh pre-finalization
only.

Measurement history: append-only; reweigh deactivates prior active event,
links `supersedes_event_id` + reason, inserts new active event; originals
never overwritten/deleted. Net load = loaded canonical − empty canonical at
Decimal scale 12; unit factor snapshotted at measurement time so later UoM
changes cannot alter historical results.

Command handlers (one handler = one transaction; handlers commit, repos
never):
- stations: create/update/activate/deactivate.
- gate entries: register/update/cancel/depart; procurement reference
  validation (org, branch, supplier consistency, contract↔PO consistency,
  product↔PO/line consistency, commitment eligibility).
- tickets: create/replacement, measurement, controlled reweigh, finalize,
  void; idempotency via `Idempotency-Key` scoped by org+operation.

Locking: active org FOR SHARE → gate entry FOR UPDATE → ticket FOR UPDATE
(`populate_existing=True`).

DTOs + queries + facade: `application/dto.py` (station/gate/ticket/event
views), `application/queries.py` (bounded list/get/detail with filters +
pagination), lazy facade exports in `procurement/__init__.py`.

API schemas/routes (`api/schemas.py`, `api/routes.py`): all endpoints guarded
via `require_permission`; decimal weights as JSON strings; protected fields
absent from request models.

Permissions (12, org-scoped, frozen seeds in migration 0037, descriptions
match `permissions.py`; registry total 107):
`gate_entries.{read,register,depart}`,
`weighbridge_stations.{read,manage}`,
`weighbridge_tickets.{read,create,weigh,reweigh,finalize,void}`,
`operations.read`.

Out of scope (not implemented): quality inspection/deductions, receipts,
inventory movements, lots, payments, AP/GL, tax, hardware/ANPR/RFID/GPS,
workflow engines, fleet management, P3.3/P3.4.

---

## C. Database

New tables/columns: `procurement.weighbridge_station`,
`procurement.gate_entry`, `procurement.weighbridge_ticket`,
`procurement.weighment_event` (full column list in migration 0037 and
`weighbridge_models.py`). `procurement.document_sequence` CHECK extended to
allow `gate_entry`/`weighbridge_ticket`.

Constraints & indexes: PKs; org-scoped unique (org,id) and (org,branch,id);
unique org code / org ticket number / org gate number; partial unique active
vehicle; partial unique one non-voided ticket per entry; partial unique one
replacement per source; partial unique active measurement role per ticket;
ticket↔event circular FKs via ALTER; composite org+branch FKs to
`org.branch`, `mdm.party`, `procurement.contract/po/po_line`,
`mdm.product/product_variant`, `mdm.unit_of_measure`, `iam.user`; CHECKs for
statuses, positive weights, loaded>empty net, result consistency, finalized/
void required fields, reweigh reason, dimension mass, version non-negative.

Referential integrity: RESTRICT FKs; org+branch composite scoping; ticket
station/gate-entry branch agreement enforced by composite FKs and handler
checks.

Migration identifier: `0037` (`0037_procurement_gate_entry_weighbridge.py`),
down_revision `0036`, single linear history (verified by
`test_migration_history.py`). Migration shape verified with
`scripts/assert_migration_shape.py` (bodies, line length ≤100, no implicit
concat, upgrade/downgrade wiring). Downgrade drops event FKs, tables in
reverse order, restores document_sequence CHECK, deletes permission seeds.

Migration upgrade results: verified locally via shape checks and unit tests;
fresh-database and populated-database PostgreSQL upgrade evidence pending
CI (no PostgreSQL locally).

---

## D. Business rules

Measurement role assignment: explicit `loaded`/`empty`; at most one active
event per role per ticket (partial unique index); recording into an occupied
active role conflicts; reweigh supersedes (deactivates prior + reason +
`supersedes_event_id`) pre-finalization only.

Net load calculation: `compute_net_load(loaded_canonical, empty_canonical)`
rejects non-positive or `loaded <= empty`; exact Decimal scale 12; never
silently swapped or absolute-valued.

Unit conversion: active mass-dimension unit required; factor snapshotted
`NUMERIC(24,12)`; canonical weight context 28 quantized to scale 12
ROUND_HALF_EVEN; historical conversion stability (snapshot immutable).

Historical precision: original `weight_value` + snapshotted unit code/factor
preserved forever; finalized ticket result columns derived from active events
at finalization and protected by CHECK invariants.

Procurement reference validation: org, branch, supplier consistency,
contract↔PO consistency, product↔PO/line consistency; active approved
contract, active/issued consuming PO, active goods product; singular primary
association per visit; contradictory references rejected.

Vehicle visit uniqueness: partial unique active vehicle per org+branch
(normalized registration); historical repeat visits allowed after
departure/cancellation.

Incomplete visit behavior: departure allowed from `registered`/`weighing`/
`weighment_completed`; no zero-weight or fabricated second measurement;
incomplete visits queryable (`list_incomplete_in_org`, `operations.read`);
cancelled/departed visits cannot be edited or re-opened.

---

## E. APIs and permissions

Implemented endpoints (prefix `/api/v1/procurement`, `org_id` + session +
CSRF):

Weighbridge stations: `POST` create, `GET` list (branch/is_active/code),
`GET {id}`, `PATCH {id}` (name only), `POST {id}/activate`, `POST
{id}/deactivate`.

Gate entries: `POST` register (Idempotency-Key), `GET` list
(branch/supplier/transporter/status/number/vehicle/contract/PO/arrival range),
`GET {id}`, `PATCH {id}` (expected_version), `POST {id}/cancel` (reason),
`POST {id}/depart` (Idempotency-Key, expected_version), `GET /incomplete`
(operations.read).

Tickets: `POST` create (Idempotency-Key; replaces_ticket_id), `GET` list
(status/finalized/voided ranges), `GET {id}`, `GET {id}/detail`,
`POST {id}/measurements` (Idempotency-Key), `GET {id}/measurements`,
`POST {id}/reweigh` (reason, Idempotency-Key), `POST {id}/finalize`
(Idempotency-Key, expected_version), `POST {id}/void` (reason, Idempotency-Key).

Required permissions (all org-scoped):
`gate_entries.read/register/depart`, `weighbridge_stations.read/manage`,
`weighbridge_tickets.read/create/weigh/reweigh/finalize/void`,
`operations.read`.

Request/response behavior: decimal weights serialize as JSON strings; 201 on
create, 200 on mutation, 204 not used for P3.2; RFC 9457 problem documents
with `procurement.*` codes (404 missing/foreign, 422 invalid/eligibility,
409 transition/conflict/version/idempotency/duplicate).

Business error handling: domain errors subclass `AppError` and reach the
central RFC 9457 handler; codes stable under `procurement.*` namespace
(`gate_entry_not_found`, `ticket_already_finalized`,
`invalid_measurement_pair`, `measurement_role_conflict`,
`vehicle_visit_conflict`, `idempotency_conflict`, `reference_invalid`, etc.).

Tenant/branch scope: every resource org-scoped; foreign document = 404;
cross-organization retrieval impossible; cross-branch station rejected
(422 `station_branch_mismatch`); composite FKs enforce branch agreement at
DB level.

---

## F. Concurrency and idempotency

Locking strategy: active org FOR SHARE (`require_active_organization`) →
gate entry FOR UPDATE → ticket FOR UPDATE (`populate_existing=True`). All
ticket mutations take gate-entry lock first, serializing departure/
finalization/reweigh/void races; loser re-reads committed state and returns
coded 409 or idempotent no-op. Measurements, reweighs, and finalization are
refused after visit departure or cancellation; voiding a finalized on-site
ticket returns the gate from `weighment_completed` to `weighing` so a
replacement can be weighed. No transaction-spanning retries invented.

Transaction boundaries: one handler = one transaction (P0.1 rule 22);
handlers commit, repositories never commit; audit staged in caller's
transaction and commits/rolls back with the operation.

Duplicate request handling: optional `Idempotency-Key` (1–128 chars) scoped
by org+operation on register, depart, ticket create, measurement, reweigh,
finalize, void. `(organization_id, operation, key)` unique with SHA-256
payload hash; same key+payload returns original result; differing payload
returns 409 `idempotency_conflict`; concurrent identical retries re-check the
idempotency record after acquiring the aggregate lock, and unique-constraint
conflicts re-check idempotency before mapping other constraints. Key never
derived from vehicle registration or measurement value alone.

Concurrent operation behavior: document numbering via atomic per-org/type/year
upsert (unique numbers even under race); one active vehicle visit per branch;
one non-voided ticket per entry; one active measurement role per ticket;
finalization is effective once; reweigh-vs-finalize yields a finalized ticket
consistent with the active measurement pair (replacement if reweigh won,
original if finalization won); void-vs-finalize leaves the ticket voided with
finalized evidence preserved if finalization won; departure-vs-finalize leaves
the visit departed with either a finalized ticket (finalization won) or no
finalization (departure won).

PostgreSQL concurrency test evidence: `tests/concurrency/
test_procurement_weighbridge_concurrency.py` (barrier-started races: duplicate
active vehicle, duplicate active ticket entry, same-role measurement conflict,
concurrent finalization, reweigh vs finalization, void vs finalization,
departure vs finalization, idempotency key conflict, unique numbering).
Executed in CI run `50985119130`: concurrency suite **72 passed, 0 failed,
0 skipped** (least-privilege runtime role).

---

## G. Verification

Actual test commands run locally:
- `python scripts/assert_migration_shape.py backend/alembic/versions/
  0037_procurement_gate_entry_weighbridge.py ...` → migration shape OK.
- `cd backend && python -m pytest tests/unit tests/architecture -q -m 'not db'`
  → **537 passed, 0 failed** (includes new `test_weighbridge_rules.py`,
  updated `test_permission_registry.py` (107 codes),
  `test_migration_history.py`, `test_docs_consistency.py`,
  `test_provision_ci_roles.py`; excludes db-marked tests).
- `python -m py_compile` on all new/modified modules → OK.
- Facade lazy-export resolution → OK (27 permissions, P3.2 DTOs/queries).

Test counts and results: 537 local unit/architecture tests pass, 0 failed,
1 warning (unrelated httpx deprecation). Permission registry: 107 codes
(100 org-scoped, 7 platform-scoped); migration 0037 seeds 12 P3.2 codes;
parity test confirms registry ⊆ migration seeds.

PostgreSQL test results (CI-authoritative, run `50985119130` on `cbf579b`,
Python 3.12 and 3.14 / PostgreSQL 17, least-privilege runtime role):
- Format check, Lint, Type check (mypy), Import-linter architecture boundary,
  Bandit, Dependency audit: all **PASS**.
- Unit and architecture tests: **537 passed**.
- Integration and db tests: **466 passed**, 0 failed, 0 skipped.
- Concurrency proof suite: **72 passed**, 0 failed, 0 skipped.
- Prove the runtime role is least-privilege: **PASS**.
- Migration chain fresh DB (`upgrade head` → `downgrade base` → `upgrade
  head`): **PASS**.
- Upgrade from deployed mid-revision (0010 → head): **PASS**.
- Populated legacy upgrade (0010 + data → head): **5 passed**.
- Export published OpenAPI contract: **PASS**.
- Final gate — every mandatory test ran, none skipped: **PASS**
  (marker-union 1070/1070 executed, 1070 collected, 0 skipped/xfailed).

CI remediation history (transparent evidence):
- Run `50975108298` (commit `3784c70`): failed Type check (P3.2 mypy errors) —
  fixed in `ea2b19a` (nonexistent `common.weight_for_db`, nullable trailer
  assignment, wrong TYPE_CHECKING module for status constants).
- Run `50977365628` (commit `ea2b19a`): failed integration tests (missing
  measured_at in helper, FK user id in test setup, station permission, audit
  count query) — fixed in `15a0324` along with PROMPT review fixes (gate-first
  ticket locking, post-departure guards, void gate status transition, replacement
  source same-gate validation, ticket decimal serialization, idempotency
  rechecks, departure-race test, decimal/rollback/scenario-L tests).
- Run `50982002982` (commit `15a0324`): failed integration (autoflush=False
  meant measurement event was not visible to active_roles query before
  ticket-status update; plus UUID JSON serialization in test helper) — fixed
  in `8560081` (explicit session.flush + stringify UUID test payloads).
- Run `50984333028` (commit `8560081`): 1 integration failure (test helper
  returned contract line id instead of PO line id) — fixed in `cbf579b`.
- Run `50985119130` (commit `cbf579b`): **SUCCESS** on both Python 3.12 and
  3.14 / PostgreSQL 17 with the counts above.

Migration verification: shape check passed; unit tests cover migration head
(0037) and schema parity (4 new ORM tables added to `_TABLES`); CI proved
fresh upgrade/downgrade-base/re-upgrade, mid-revision 0010→head upgrade, and
populated legacy 0010+data→head upgrade.

Regression results: all existing unit/architecture and integration tests pass;
nothing weakened, deleted, or skipped; CI marker-union gate confirms 1070
executed / 1070 collected / 0 skipped.

---

## H. Changed files

Meaningful additions:
- `backend/alembic/versions/0037_procurement_gate_entry_weighbridge.py` —
  migration 0037: 4 tables, circular ticket↔event FKs, indexes/partial
  uniques, transport FK/index, frozen permission seeds, document_sequence
  CHECK extension, downgrade.
- `backend/src/pyrb/modules/procurement/domain/weighbridge_rules.py` — pure
  rules (normalization, weight/canonical/net, state machines, reference
  helpers, constants).
- `backend/src/pyrb/modules/procurement/infrastructure/weighbridge_models.py`
  — ORM models `WeighbridgeStation`, `GateEntry`, `WeighbridgeTicket`,
  `WeighmentEvent`.
- `backend/src/pyrb/modules/procurement/application/commands/{stations,
  gate_entries, tickets}.py` — command handlers.
- `backend/src/pyrb/modules/procurement/application/dto.py` — P3.2 views.
- `backend/src/pyrb/modules/procurement/application/queries.py` — P3.2
  bounded queries + views.
- `backend/src/pyrb/modules/procurement/api/{schemas,routes}.py` — P3.2
  schemas + routes.
- `backend/src/pyrb/modules/procurement/__init__.py` — lazy facade exports.
- Tests: `tests/unit/procurement/test_weighbridge_rules.py`,
  `tests/integration/procurement/test_weighbridge.py`,
  `tests/concurrency/test_procurement_weighbridge_concurrency.py`.

Meaningful modifications:
- `domain/errors.py` — P3.2 error classes appended.
- `application/permissions.py` — P3.2 permission constants + descriptions
  (registry 107).
- `application/commands/common.py` — idempotency helpers + reference
  validation reuse.
- `infrastructure/models.py` — `document_sequence` CHECK extended.
- `infrastructure/repositories.py` — P3.2 repositories + `active_for_vehicle`.
- `platform/audit/catalogue.py` — P3.2 action constants.
- `tests/unit/iam/test_permission_registry.py` — EXPECTED_ORG_CODES + 12 codes.
- `tests/architecture/test_migration_history.py` — 0037 merged-seed list.
- `tests/integration/test_import_expiration_migration.py` — head 0036→0037.
- `tests/integration/test_schema_parity.py` — 4 new ORM tables.
- `scripts/provision_ci_roles.py` — runtime grants for 4 new tables.
- `tests/unit/iam/test_provision_ci_roles.py` — grant assertions.
- Docs: `modules/procurement/README.md`, `docs/project/{STATUS.md,OPEN-
  ISSUES.md,PHASE3-GATES.md}`, `docs/guides/getting-started.md`.

Post-CI / PROMPT-review fixes (commits `ea2b19a`, `15a0324`, `8560081`,
`cbf579b`):
- `tickets.py`: explicit `session.flush()` before active-role query
  (autoflush=False); finalize raises `TicketVoidedError`/`TicketFinalizedError`;
  all ticket mutations lock gate entry before ticket; measurements/reweigh/
  finalize rejected after departure/cancellation; voiding a finalized on-site
  ticket returns gate to `weighing`; replacement requires source on same gate
  entry and audits `replacement_created`; concurrent identical idempotency
  rechecks.
- `gate_entries.py`: register constraint handling checks idempotency before
  active-vehicle conflict; nullable trailer update type-safe.
- `api/routes.py`: ticket canonical/net decimals serialized as JSON strings.
- Tests: added scenario L, MAUND decimal persistence, failed-finalization
  rollback, departure-vs-finalization race; fixed helper defaults and
  interleaving-independent race assertions; README updated for new invariants.

Unrelated changes (preserved, NOT staged/committed): `.gate-logs/*`,
`.gitignore`, untracked `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`,
unrelated modifications to `alembic/versions/0030`/`0031` and `scripts/*`.

---

## I. Remaining issues

Unresolved defects: none known; CI run `50985119130` passed all mandatory
suites (unit/architecture, integration/db, concurrency, least-privilege,
fresh/mid-revision/populated migrations, OpenAPI export, marker-union gate).

Known limitations:
- PostgreSQL evidence is CI-authoritative (run `50985119130`); local Termux
  has no PostgreSQL so DB tests cannot run locally.
- Branch-scoped grant provisioning deferred (ADR-029); permissions remain
  org-scoped while every command validates branch/reference ownership
  (same D12 B3 boundary as org warehouses).
- Same-actor register/depart/weigh/finalize/void permitted when all distinct
  capabilities held (no separation-of-duty rule in P1.2; documented).
- Fiscal periods do not gate weighbridge operations (no postings in P3.2).
- `measured_at` must not be in the future; no explicit backdating policy
  beyond that (server-recorded timestamps).
- At most one primary procurement association per visit (singular fields;
  multiple simultaneous commercial references per visit deferred).
- Station physical location/capacity/calibration omitted (no hardware
  subsystem; not required by approved specs).
- Voiding a finalized ticket is permitted in P3.2 because no downstream
  receipt/inventory record exists yet; P3.3/P3.4 must reference only
  `finalized` tickets and detect voided/superseded tickets.

Technical debt: none introduced beyond documented limitations.

Architectural assumptions: org-scoped permissions (branch-grant provisioning
absent); universal unit snapshot conversion only (goods-only products for
expected product); manual measurements only (`entry_source='manual'`).

Deferred functionality: P3.3 (quality inspection & procurement deductions)
and P3.4; quality deductions not physical weight; no purchase receipt or
inventory movement; no accounting/settlement.

Integration risks for P3.3: P3.3 must treat `net_load_weight` as a
measurement fact, not quality acceptance/payable quantity; must reference
only `finalized` tickets; must detect voided/superseded tickets before
building on them; P3.2 provides no auto-creation hook for receipts/inventory/
accounting.

---

## J. Git state

Starting commit: `4c1d333` (P3.1 CI evidence/docs; P3.1 implementation at
`be5aaf3` + `dfb510e`).
Implementation commit hashes:
- `3470764` feat(procurement): implement P3.2 domain layer, migration 0037,
  and test infrastructure
- `c78bbcf` feat(procurement): implement P3.2 command handlers, DTOs,
  queries, and API
- `2fd82be` test(procurement): add P3.2 unit, integration, and concurrency
  tests
- `88f9e60` docs(procurement): document P3.2 model, lifecycles, API,
  permissions, handoff
- `8fee2a7` fix(procurement): apply ruff lint and format fixes to P3.2 code
- `3784c70` docs(remediation): record final P3.2 handoff report A–K
- `ea2b19a` fix(procurement): resolve mypy type-check errors in P3.2 code
- `15a0324` fix(procurement): fix P3.2 integration failures and harden ticket
  locking
- `8560081` fix(procurement): flush measurement before active-role query;
  stringify UUID test payloads
- `cbf579b` fix(procurement): return PO line id from `_approved_po` test helper
Plus inspection-report commit `bf6757b` pushed with this batch.
Current branch: `main`, tracking `origin/main`.
Push status: pushed to `origin/main` (`4c1d333` → `cbf579b`); CI run
`50985119130` on `cbf579b` is green on both Python 3.12 and 3.14.
Remaining uncommitted changes: unrelated pre-existing user changes only
(`.gate-logs/*`, `.gitignore`, untracked `AGENTS.md`/`PROJECT_GUIDE.md`/
`PROMPT.md`, unrelated `alembic/versions/0030`/`0031` and `scripts/*`);
none staged, none part of P3.2.

---

## K. Acceptance assessment

Evaluation of applicable definition-of-done criteria (PROMPT §24):

Satisfied (evidenced locally and by CI run `50985119130` on `cbf579b`):
repository and specs inspected; P3.1 integration points verified; gate-entry
registration implemented; vehicle visit lifecycle enforced (including
post-departure/cancellation guards); weighbridge station references
implemented; weighbridge tickets implemented; individual measurement history
preserved; loaded-first and empty-first weighing supported; physical net load
calculated correctly; exact decimal arithmetic; P2.3 conversion rules
integrated; historical conversion stability (snapshot) implemented and tested
with MAUND; invalid measurement pairs rejected; controlled reweighing auditable;
finalized tickets protected from ordinary edits; voiding preserves historical
evidence; document numbering concurrency-safe; duplicate requests handled
idempotently; concurrent operations preserve invariants (72 concurrency tests);
P3.1 commercial references validated; commercial allocation not modified;
tenant/branch isolation enforced; P1.2 permissions integrated (107 registry,
0037 seeds match); P1.4 audit integrated; new migration 0037 upgrades fresh,
mid-revision, and populated databases and downgrades to base cleanly;
PostgreSQL integration/db suite passes (466); existing regression tests pass
(537 unit/architecture); full CI passes on Python 3.12 and 3.14 / PostgreSQL
17 with marker-union gate 1070/1070, 0 skipped; documentation matches
implementation; P3.3/P3.4 boundaries documented; no quality deduction/receipt/
inventory/accounting implemented.

Not yet evidenced: independent owner review/acceptance (not self-claimed).

Overall status: **READY FOR INDEPENDENT REVIEW** — implementation complete;
local verification (537 unit/architecture, migration shape, permission parity,
compile, ruff, mypy on P3.2 code) and CI run `50985119130` on commit `cbf579b`
(537 unit/architecture, 466 integration/db, 72 concurrency, 5 legacy-upgrade,
1070/1070 marker-union, 0 skipped; Python 3.12 and 3.14 / PostgreSQL 17) are
green. Independent acceptance is not claimed on the author's behalf.

BLOCKED: no.
