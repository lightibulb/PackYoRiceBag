
# REMEDIATION.md — P3.2 Gate Entry & Weighbridge Operations — FINAL HANDOFF (A–K)

Implementation commit range on `main`/`origin/main`: `3470764` (domain layer +
migration 0037 + test infrastructure), `c78bbcf` (command handlers, DTOs,
queries, API), `2fd82be` (unit/integration/concurrency tests),
`88f9e60` (documentation), `8fee2a7` (ruff lint/format), `3784c70` (A–K
handoff report), `ea2b19a` (mypy type fixes), `15a0324` (integration fixes,
gate/ticket locking and departure guards), `8560081` (measurement flush before
active-role query), `cbf579b` (PO line test helper fix), `5b4d28c` (incomplete
route/operational queries/bounded history/strict requests), `a7c28b9`
(measurement time policy/version counters/void deactivation), `e350f7d` (audit
branch/arrived event/vehicle format), `41e3ffd` (test coverage for audit
findings), `ba964c9` (explicit arrival_at for arrived audit), `4746ef7`
(P2.3-compliant Scenario K conversion change). Preceded by `bf6757b` (P3.2
inspection report). Push status: pushed to `origin/main`
(`4c1d333` → `4746ef7`). CI run `51025806405` on `4746ef7`: **SUCCESS** on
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
Executed in CI run `51025806405`: concurrency suite **75 passed, 0 failed,
0 skipped** (least-privilege runtime role). Includes transaction rollback,
referential integrity and decimal-persistence tests added by the post-audit
remediation.

---

## G. Verification

Actual test commands run locally:
- `python scripts/assert_migration_shape.py backend/alembic/versions/
  0037_procurement_gate_entry_weighbridge.py ...` → migration shape OK.
- `cd backend && python -m pytest tests/unit tests/architecture -q -m 'not db'`
  → **542 passed, 0 failed** (includes new `test_weighbridge_rules.py`,
  `test_weighbridge_reference_idempotency.py`, updated
  `test_permission_registry.py` (107 codes), `test_migration_history.py`,
  `test_docs_consistency.py`, `test_provision_ci_roles.py`; excludes db-marked
  tests).
- `python -m py_compile` on all new/modified modules → OK.
- Facade lazy-export resolution → OK (27 permissions, P3.2 DTOs/queries).

Test counts and results: 542 local unit/architecture tests pass, 0 failed,
1 warning (unrelated httpx deprecation). Permission registry: 107 codes
(100 org-scoped, 7 platform-scoped); migration 0037 seeds 12 P3.2 codes;
parity test confirms registry ⊆ migration seeds.

PostgreSQL test results (CI-authoritative, run `51025806405` on `4746ef7`,
Python 3.12 and 3.14 / PostgreSQL 17, least-privilege runtime role):
- Format check, Lint, Type check (mypy), Import-linter architecture boundary,
  Bandit, Dependency audit: all **PASS**.
- Unit and architecture tests: **542 passed**.
- Integration and db tests: **478 passed**, 0 failed, 0 skipped.
- Concurrency proof suite: **75 passed**, 0 failed, 0 skipped.
- Prove the runtime role is least-privilege: **PASS**.
- Migration chain fresh DB (`upgrade head` → `downgrade base` → `upgrade
  head`): **PASS**.
- Upgrade from deployed mid-revision (0010 → head): **PASS**.
- Populated legacy upgrade (0010 + data → head): **5 passed**.
- Export published OpenAPI contract: **PASS**.
- Final gate — every mandatory test ran, none skipped: **PASS**
  (marker-union 1090/1090 executed, 1090 collected, 0 skipped/xfailed).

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
- Run `50985119130` (commit `cbf579b`): **SUCCESS** (537 unit, 466 integration,
  72 concurrency, 5 legacy, 1070/1070 marker-union).
- Post-audit remediation run `51022683684` (commit `41e3ffd`): integration
  failed because `GateEntry.arrival_at` server default was None before flush
  when the new arrived-audit called `isoformat` — fixed in `ba964c9` by setting
  arrival_at explicitly at registration.
- Run `51024364094` (commit `ba964c9`): one Scenario K failure because P2.3
  enforces immutable unit definitions (`mdm.unit_definition_immutable`) —
  fixed in `4746ef7` by modelling the configuration change as deactivating the
  old unit and adding a new unit with a different factor.
- Run `51025806405` (commit `4746ef7`): **SUCCESS** on both Python 3.12 and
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

Unresolved defects: none known; CI run `51025806405` passed all mandatory
suites (unit/architecture, integration/db, concurrency, least-privilege,
fresh/mid-revision/populated migrations, OpenAPI export, marker-union gate).

Known limitations (deliberate/documented):
- PostgreSQL evidence is CI-authoritative (run `51025806405`); local Termux
  has no PostgreSQL so DB tests cannot run locally.
- Branch-scoped grant provisioning deferred (ADR-029); permissions remain
  org-scoped while every command validates branch/reference ownership
  (same D12 B3 boundary as org warehouses).
- Same-actor register/depart/weigh/finalize/void permitted when all distinct
  capabilities held (no separation-of-duty rule in P1.2; documented).
- Fiscal periods do not gate weighbridge operations (no postings in P3.2).
- Measurement-time policy is defined: actual time may not be in the future,
  must be at/after gate arrival (60s skew), and a reweigh may not precede the
  superseded measurement; backdating within the open visit is allowed under the
  same weigh/reweigh permission. Non-issue, documented in README.
- At most one primary procurement association per visit (singular fields;
  multiple simultaneous commercial references per visit deferred).
- Station physical location/capacity/calibration omitted; one station per
  ticket and cross-station weighing not supported (documented).
- Voiding a finalized ticket is permitted in P3.2 because no downstream
  receipt/inventory record exists yet; P3.3/P3.4 must reference only
  `finalized` tickets and detect voided/superseded tickets. Voiding deactivates
  measurement rows while preserving them.
- P3.2 write actions audit `outcome=success`; requests denied before handlers
  (auth/permission) are rejected by the platform access-control path and are
  not P3.2 business-audit events.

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
- `5b4d28c` fix(procurement): fix incomplete route, bound measurement history,
  add operational queries
- `a7c28b9` fix(procurement): enforce measurement time policy, version
  counters, void deactivation
- `e350f7d` fix(procurement): populate audit branch, emit arrived event,
  relax vehicle format
- `41e3ffd` test(procurement): cover P3.2 audit findings and missing PROMPT
  scenarios
- `ba964c9` fix(procurement): set gate arrival_at at registration for arrived
  audit
- `4746ef7` test(procurement): use P2.3-compliant unit config change in
  Scenario K
- `3fb58e7` docs(procurement): document post-audit policies, APIs, and CI
  evidence
Plus inspection-report commit `bf6757b` pushed with this batch.
Current branch: `main`, tracking `origin/main`.
Push status: pushed to `origin/main` (`4c1d333` → `4746ef7`); CI run
`51025806405` on `4746ef7` is green on both Python 3.12 and 3.14.
Remaining uncommitted changes: unrelated pre-existing user changes only
(`.gate-logs/*`, `.gitignore`, untracked `AGENTS.md`/`PROJECT_GUIDE.md`/
`PROMPT.md`, unrelated `alembic/versions/0030`/`0031` and `scripts/*`);
none staged, none part of P3.2.

---

## K. Acceptance assessment

Evaluation of applicable definition-of-done criteria (PROMPT §24):

Satisfied (evidenced locally and by CI run `51025806405` on `4746ef7`):
repository and specs inspected; P3.1 integration points verified; gate-entry
registration implemented; vehicle visit lifecycle enforced (including
post-departure/cancellation guards); weighbridge station references
implemented; weighbridge tickets implemented; individual measurement history
preserved and bounded; loaded-first and empty-first weighing supported; physical
net load calculated correctly; exact decimal arithmetic; P2.3 conversion rules
integrated; historical conversion stability (snapshot) implemented and tested
with a real post-finalization conversion configuration change; invalid
measurement pairs rejected; controlled reweighing auditable; finalized tickets
protected from ordinary edits; voiding preserves historical evidence and
deactivates readings; document numbering concurrency-safe; duplicate requests
handled idempotently; concurrent operations preserve invariants (75 concurrency
tests incl. rollback/referential integrity/decimal); P3.1 commercial references
validated (including inactive supplier/ineligible PO tests); commercial
allocation not modified; tenant/branch isolation enforced; P1.2 permissions
integrated (107 registry, 0037 seeds match, write-permission denial tests);
P1.4 audit integrated (branch_id populated, arrived event emitted); new
migration 0037 upgrades fresh, mid-revision, and populated databases and
downgrades to base cleanly; PostgreSQL integration/db suite passes (478);
existing regression tests pass (542 unit/architecture); full CI passes on
Python 3.12 and 3.14 / PostgreSQL 17 with marker-union gate 1090/1090, 0
skipped; documentation matches implementation; P3.3/P3.4 boundaries documented;
no quality deduction/receipt/inventory/accounting implemented.

Not yet evidenced: independent owner review/acceptance (not self-claimed).

Overall status: **READY FOR INDEPENDENT REVIEW** — implementation complete;
local verification (542 unit/architecture, migration shape, permission parity,
compile, ruff, mypy on P3.2 code) and CI run `51025806405` on commit `4746ef7`
(542 unit/architecture, 478 integration/db, 75 concurrency, 5 legacy-upgrade,
1090/1090 marker-union, 0 skipped; Python 3.12 and 3.14 / PostgreSQL 17) are
green. Independent acceptance is not claimed on the author's behalf.

BLOCKED: no.

---

## Post-audit verification remediation (2026-12-22)

Independent-style verification against `PROMPT.md` found the following; all
code-fixable items were resolved, tested, and committed separately:

| # | Finding | Resolution | Commit |
|---|---|---|---|
| 1 | `GET /gate-entries/incomplete` shadowed by `/{id}` | Static route declared before dynamic route; endpoint tested | `5b4d28c` |
| 2 | Unbounded measurement history/detail | `limit`/`offset` (max 200) added to measurement history and ticket/gate detail; tests | `5b4d28c` |
| 3 | Scenario K did not change conversion config | Deactivate MAUND + add MAUND2 with new factor (P2.3 unit definitions immutable); verify historical snapshot/net unchanged | `4746ef7` |
| 4 | No timestamp sequence/backdating policy | Policy enforced (not future, >= arrival − 60s, reweigh >= superseded − 60s); new `measurement_sequence_invalid` error; docs/tests | `a7c28b9`, `41e3ffd` |
| 5 | Voided ticket events remained `is_active` | Void clears active flag on measurements while preserving rows; tests | `a7c28b9` |
| 6 | Audit `branch_id` NULL | `user_action_spec` accepts branch_id; P3.2 gate/ticket/station audits populate it; test | `e350f7d` |
| 7 | `gate_entry.arrived` never emitted | Registration emits registered + arrived; arrival_at set explicitly; test | `e350f7d`, `ba964c9` |
| 8 | Unit tests missing reference/idempotency | New `test_weighbridge_reference_idempotency.py` | `41e3ffd` |
| 9 | Concurrency category gaps (rollback/RI/decimal) | Added 3 concurrency-marked PostgreSQL tests | `41e3ffd` |
| 10 | Authorization/isolation test gaps | Added 401, write-permission denials, cross-org ticket/measurement/detail, inactive supplier/ineligible PO, protected fields, lifecycle bypass tests | `41e3ffd` |
| 11 | Documentation gaps (time/backdating, vehicle config, incomplete policy, per-transition matrix, correction rules, cross-station, bounded lists, P3.3/P3.4 handoff, retry/numbering) | Module README and getting-started updated | `3fb58e7` |
| 12 | Version counters missed measurement/finalize/void side effects | Ticket/gate version increments on measurement, reweigh, and gate status side effects; test | `a7c28b9` |
| 13 | Operational queries partial | `statuses[]` filters on gate/ticket lists + fixed incomplete endpoint; bounded detail endpoints | `5b4d28c` |
| 14 | Replacement relationship one-directional | `GET /tickets/{id}/replacement`; test | `5b4d28c` |
| 15 | Gate detail query not exposed | `GET /gate-entries/{id}/detail`; test | `5b4d28c` |
| 16 | No explicit invalid measurement sequence error / protected fields | Error added; request schemas `extra=forbid`; tests | `5b4d28c`, `a7c28b9` |
| 17 | Rigid vehicle registration regex | Printable display preserved; alphanumeric comparison; punctuation accepted; test | `e350f7d` |

Remaining documented boundaries (not safely implementable inside P3.2 without
broader architecture decisions): branch-level grant provisioning (ADR-029),
platform-level audit of pre-handler auth/permission denials, and deliberate
optional omissions (driver identity, vehicle master, station capacity/location,
cross-station weighing). All are documented in the module README and
`OPEN-ISSUES.md`.

---

# P3.3 — Quality Inspection & Procurement Deductions

## A. Repository inspection (recorded before implementation)

- **Starting commit/branch:** `cf13686` on `main` (working tree has unrelated
  pre-existing user changes; preserved and not committed).
- **Current migration head:** `0037` (`0037_procurement_gate_entry_weighbridge.py`).
- **Permission registry at start:** 107 organization-scoped capabilities (12
  P3.2 procurement capabilities seeded by 0037); org-scoped authorization with
  branch validation on documents (ADR-029 / D12 B3 boundary documented).
- **Documents inspected:** `AGENTS.md`, `PROMPT.md` (P3.3), `REMEDIATION.md`;
  P0.1 (`05-bounded-contexts`, `06-domain-model`, ADR-015), P0.2 (`04-backend-
  structure`, `07-shared-code-policy`, `09-domain-logic-placement`), P0.3
  (`03-logical-organization`, `05-integrity-relationships`, `10-org-isolation`),
  P0.4 (`05-backend-testing`, `07-concurrency-catalogue`, `08-domain-invariant-
  catalogue`, `10-numerical-property`); `docs/project/STATUS.md`,
  `OPEN-ISSUES.md`, `PHASE3-GATES.md`; procurement module README; P3.1/P3.2
  migrations 0036/0037 and code; permission registry; audit catalogue/service;
  MDM UoM/product models; CI workflow and least-privilege role provisioning.
- **Existing components to reuse:** platform `AppError`/RFC 9457 handling,
  `AuthorizationContext`/`require_permission`, org-active guard, audit
  `AuditRecorder`/`user_action_spec` (same-transaction, `branch_id` populated),
  procurement `document_sequence` + `IdempotencyRecord` conventions,
  `Contract`/`ContractLine`/`PurchaseOrder`/`PurchaseOrderLine` references,
  `GateEntry`/`WeighbridgeTicket`/`WeighmentEvent` finalized net-load evidence,
  P2.3 `UnitOfMeasure` snapshots, Decimal context/rounding conventions, and the
  P3.2 repository/locking/transaction/test patterns.
- **P3.1 integration findings:** contracts and purchase orders snapshot
  commercial terms and line quantities/prices/factors, but have NO structured
  quality specification or deduction fields; `commercial_terms`/`commercial_notes`
  are free text and must not be reinterpreted as executable rules. Contract/PO
  branch + supplier + product/line consistency already exists in
  `common.resolve_procurement_references`. Quality evaluation must not alter
  contract/PO status, allocation, ordered quantities, or prices.
- **P3.2 integration findings:** finalized tickets are eligible only when
  `status='finalized'`, non-voided, with committed loaded/empty event ids,
  positive canonical `net_load_weight`, org+branch consistent gate entry and
  station. `handle_void_ticket` locks gate then ticket and deactivates
  measurements. P3.3 must coordinate with that lock order so a finalized
  quality decision cannot silently remain valid against a concurrently voided
  ticket.
- **Existing quality functionality:** none (no quality tables, routes,
  permissions, or calculation engine). P3.2 explicitly excluded quality.
- **Architectural ambiguity resolved conservatively:** P0.1 names a `weighqc`
  bounded context for inspections while procurement owns typed deduction
  computation; the repository has no `weighqc` module and P3.2 placed the
  weighbridge inside `procurement`/schema `procurement`. Adding a new module
  would be an unapproved architecture change and a competing representation.
  P3.3 will therefore live in the existing `procurement` module and schema
  (migration 0038), reusing P3.1/P3.2 models. This is recorded as an
  architectural assumption for independent review.
- **Proposed domain model:** org/branch-scoped quality parameter definitions
  (percentage-only bounded representation), versioned quality specifications
  with requirements and effective dates, versioned typed deduction policies,
  branch-scoped quality inspections linked to a finalized ticket/gate/commercial
  references with a pinned specification version, samples, append-only
  observations (supersession/correction history), immutable evaluations with
  deduction lines and calculation trace, and one authoritative quality decision
  per inspection (with reinspection chain and supersession).
- **Proposed calculation strategy:** pure domain engine separate from persistence
  and API; Decimal context 28, percentage points 0..100 with <=6 dp, canonical KG
  net load at scale 12, explicit policy types (`no_deduction`,
  `moisture_direct_percentage_point`, `dry_matter_equivalent`,
  `impurity_percentage`, `fixed_mass_deduction`, `packaging_tare`), explicit
  basis (`original_net_load` vs `remaining_after_previous`), explicit rule order,
  half-even final quantization at policy scale (default 12), no bonus below
  reference moisture, no arbitrary expressions, duplicate rule-key rejection,
  and full snapshot/trace stored on evaluation.
- **Proposed lifecycles:** specification/policy `draft -> approved -> active ->
  retired` (draft editable; approved/active immutable; new version required for
  changes); inspection `draft -> sampling -> ready_for_evaluation -> evaluated
  -> pending_review -> finalized`, plus `superseded`/`voided`; one authoritative
  evaluation flag and one authoritative decision per ticket enforced by partial
  unique indexes.
- **Proposed concurrency strategy:** org `FOR SHARE` first; quality aggregate
  row `FOR UPDATE` (gate/ticket lock order preserved for ticket invalidation);
  finalization locks inspection then ticket (gate->ticket order consistent with
  P3.2), revalidates ticket eligibility/status, authoritative observation set,
  pinned active specification/policies, and recomputes/verifies the evaluation
  before commit; optimistic `expected_version` on draft/finalize operations;
  idempotency records for create/observe/evaluate/finalize/reinspect/override/
  void; real PostgreSQL barrier tests.
- **Existing defects blocking P3.3:** none found in P3.1/P3.2 that block P3.3;
  P3.2 green CI and documented boundaries remain intact. One platform boundary
  remains inherited: branch-level grant provisioning is deferred (org-scoped
  capabilities), so branch consistency is enforced on document references.

---

## P3.3 Final Handoff (A–K)

### A. Repository inspection

Recorded before implementation in the P3.3 section above (starting commit
`cf13686`, branch `main`, migration head `0037`, P3.1/P3.2 implementations and
foundations inspected). Architectural ambiguity: P0.1 names a conceptual
`weighqc` context, but this repository has no `weighqc` module and P3.2 placed
the weighbridge in `procurement`; P3.3 therefore lives in the existing
`procurement` module/schema (no architecture change or new dependency).

### B. Implementation summary

- Parameter definitions (percentage points, bounded range/scale).
- Versioned quality specifications and requirements with thresholds/effective
  dates and contract/product/branch scoping.
- Versioned typed deduction policies with explicit effective dates, approval
  lifecycle, rounding scale, basis, and effect.
- Quality inspections linked to finalized/non-voided P3.2 tickets with
  gate/commercial reference consistency validation and pinned spec version.
- Samples and append-only observations with explicit designated-sample
  authority, duplicate/conflict handling, and controlled correction/supersession.
- Deterministic evaluation engine separated from persistence/API, with full
  inputs/specification/policy snapshots and deduction lines.
- Decision lifecycle with acceptance, rejection, conditional acceptance,
  requires-review, authorized override with separate preserved recommendation,
  reinspection chain, supersession, and voiding.
- One authoritative decision per ticket; live receiving eligibility also checks
  ticket status. Migrations 0038, 12 permissions, audit events, bounded queries,
  idempotency, and share/exclusive lock coordination.

Lifecycles:
- Specification/policy: `draft -> approved -> active -> retired` (approved may
  retire directly; retired terminal; new versions required for edits).
- Inspection: `draft -> sampling -> ready_for_evaluation -> evaluated ->
  pending_review -> finalized`, plus `superseded`/`voided`.
- Evaluation: immutable snapshots; correction invalidates current pointer;
  historical evaluations remain readable; finalization recomputes/verifies.
- Reinspection/correction: reinspection creates a draft replacement pinning same
  ticket/spec, supersedes original and deactivates old decision authority;
  observation correction before finalization supersedes old row with reason;
  finalized observations are immutable (reinspect/void instead).

### C. Calculation model

Supported policies and exact formulas (see module README for details):
- `no_deduction` (zero line retained)
- `moisture_direct_percentage_point`: `net * max(0, observed - ref) / 100`
- `dry_matter_equivalent`: `deduction = max(0, net - net*(100-observed)/(100-ref))`,
  ref < 100, no bonus below ref
- `impurity_percentage`: `basis * observed / 100`, basis `original_net_load` or
  `remaining_after_previous`
- `fixed_mass_deduction`: fixed canonical KG amount, explicit basis
- `packaging_tare`: `packaging_quantity * tare_per_package_kg` on original net
  load, spec-level only; missing quantity fails; no invented bag count

Percentage points (18=18%), scale <=6, 0..100; binary floats/bools/NaN/Inf/
percent-suffix/exponent/negative/>100 rejected. Decimal context 28; line
quantization half-even at policy rounding scale (default 12); exact final
total/adjusted at scale 12; no premature rounding. Independent vs sequential
explicit basis; ordered by requirement sequence; stable rule keys; duplicate
policy/rule rejected. Worked examples: direct 10,000x4/100=400 -> 9,600;
dry-matter 10,000x82/86=9,534.883720930233 -> deduction 465.116279069767;
independent 4%+2%=600 -> 9,400; sequential 4% then 2%=592 -> 9,408; packaging
200x0.05=10 -> with 400 moisture total 410 -> 9,590. Historical stability via
immutable spec/policy versions and stored JSONB/evaluation/line snapshots.

### D. Database

Migration `0038_procurement_quality_inspection.py` (down_revision `0037`) creates
10 tables in schema `procurement`, extends `document_sequence` allow-list with
`quality_inspection`, adds composite org/branch FKs, status/range/positive
checks, partial unique indexes (active inspection per ticket, non-voided
reinspection per source, active observation per sample+parameter, one decision
per inspection, one authoritative decision per ticket, spec/policy code+version
uniqueness), operational indexes, circular inspection->sample/evaluation FKs
via ALTER, and 12 frozen permission seeds. Downgrade drops tables/FKs/indexes and
restores the prior document_sequence constraint and deletes seeded permissions.
Migration shape script passes. Fresh/mid-revision/populated upgrade evidence is
CI-authoritative.

### E. APIs and permissions

Endpoints documented in module README (parameters, policies, specifications,
requirements, inspections, samples, designated sample, observations/correction,
evaluate, current/listed/detail evaluations, submit-review, finalize, decision,
reinspect, void, operational inspection views and decisions). Request schemas
reject unknown fields; responses serialize decimals as strings; lists bounded
limit<=200 with deterministic ordering; errors are RFC 9457 `procurement.*`
codes. 12 new org-scoped permissions (registry 119; migration 0038 seeds match
via contract test). Branch/reference scope validated; foreign IDs return 404.

### F. Concurrency and idempotency

Lock order: active org FOR SHARE -> gate_entry FOR UPDATE -> weighbridge_ticket
FOR UPDATE -> quality_inspection FOR UPDATE -> spec/policy locks. P3.2 ticket
void locks gate->ticket; P3.3 evaluation/finalization revalidate actual ticket
evidence after locks. Finalization recomputes and verifies current evaluation,
rejecting stale inputs; failed transactions roll back all effects. Policy
retirement coordinated with spec approval/evaluation via policy row locks and
non-retired-reference check. Idempotency keys accepted for create, sample,
observation, correction, evaluation, submit-review, finalize, reinspect, void;
payload mismatch -> 409 conflict; retries return original resource. PostgreSQL
concurrency suite covers 11 race/integrity/rollback/decimal cases.

### G. Verification

Local commands/results:
- `ruff check` and `ruff format --check` on changed source/tests/scripts -> clean.
- `python scripts/assert_migration_shape.py` on 0038 -> OK.
- `python -m pytest tests/unit tests/architecture -q -m 'not db'` -> 566 passed
  (includes 24 new pure engine tests, updated permission registry 119 codes,
  migration history pin 0038, docs consistency, role-grant contract tests).
- `python -m pytest tests/architecture tests/unit/procurement
  tests/unit/iam/test_permission_registry.py
  tests/unit/iam/test_provision_ci_roles.py -q -m 'not db'` -> 106 passed.
- `python -m mypy` -> only pre-existing local argon2 import errors
  (`auth_service.py`); P3.3 code clean.
- OpenAPI generation smoke test -> 34 P3.3 paths, no schema errors.
- Local PostgreSQL unavailable in Termux; PostgreSQL suites are CI-authoritative.

CI history (transparent):
- Run `51059422050` on commit `d4702f1`: integration/db failed on both Python
  3.12 and 3.14 (20 failures, 486 passed) with three root causes: (1) readiness
  query ran before newly added sample/observation rows were flushed under
  `autoflush=False` (most tests returned not-ready); (2) inspection-create
  idempotency hash included server-defaulted timestamps rather than the client
  payload shape; (3) existing import-expiration migration test pinned head
  `0037` and was updated to `0038` (regression assertion update justified by the
  new forward migration). Fixed in `f62fbaa` with explicit flushes and stable
  digest. Migration 0038 itself applied cleanly in CI before the tests ran.
- Run `51068259326` on commit `f62fbaa`: integration/db passed on both Python
  versions (506 passed), but concurrency failed on 3 P3.3 tests with
  `QualityEvaluationStaleError`: direct-command fixtures retained an
  unrefreshed Decimal scale (`18` vs DB `18.000000`) in the stored evaluation
  input snapshot. Fixed in `681fe2f` by canonicalizing snapshot numeric scale
  (6dp percentages, 12dp net load).
- Run `51070538914` on commit `681fe2f` (Python 3.12 and 3.14 / PostgreSQL 17):
  **SUCCESS** on both versions — 566 unit/architecture, 506 integration/db, 86
  concurrency, 5 legacy-upgrade, marker-union gate 1153/1153 executed, 0
  skipped/xfailed (format, lint, mypy, import-linter, bandit, dependency audit,
  least-privilege role probe, fresh/mid-revision/populated migrations, OpenAPI
  export all passed).

### H. Changed files

- Migration: `backend/alembic/versions/0038_procurement_quality_inspection.py`;
  `backend/alembic/env.py` imports quality models.
- Domain: `procurement/domain/quality_rules.py` (new), `domain/errors.py`.
- Persistence: `infrastructure/quality_models.py`,
  `infrastructure/quality_repositories.py` (new), `infrastructure/models.py`
  (document sequence allow-list), `application/commands/common.py` (`QI` prefix).
- Application: `application/commands/quality_common.py`,
  `quality_specifications.py`, `quality_inspections.py` (new),
  `application/quality_queries.py` (new), `application/dto.py`,
  `application/permissions.py`.
- API: `api/schemas.py`, `api/routes.py`.
- Audit: `platform/audit/catalogue.py`.
- Tests: `tests/unit/procurement/test_quality_rules.py`,
  `tests/integration/procurement/test_quality.py`,
  `tests/concurrency/test_procurement_quality_concurrency.py` (new);
  `tests/unit/iam/test_permission_registry.py` (12 new codes).
- Tooling/docs: `scripts/provision_ci_roles.py` (new table grants),
  `docs/project/STATUS.md`, `OPEN-ISSUES.md`, `PHASE3-GATES.md`,
  `docs/guides/getting-started.md`, `procurement/README.md`, `REMEDIATION.md`.
- Regression assertion update: `tests/integration/test_import_expiration_migration.py`
  head expectation `0037 -> 0038` (justified by migration 0038; no behavior
  weakened). `tests/architecture/test_migration_history.py` pins 0038 to the
  frozen-literal migration contract.
- Unrelated pre-existing working-tree changes preserved and not committed:
  `.gate-logs/*`, `.gitignore`, alembic 0030/0031, several `scripts/*`, and
  untracked `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`.

### I. Remaining issues

- No known unresolved P3.3 defects; CI verification pending/finalized below.
- Architectural assumption: quality tables owned by existing `procurement`
  module/schema rather than a separate `weighqc` module.
- P3.1 free-text commercial terms are not executable and require explicit P3.3
  contract-scoped specifications.
- Branch-level grant provisioning deferred (ADR-029 / D12 B3); org-scoped
  capabilities with branch/document consistency enforcement.
- Pre-handler auth/permission denials are platform access-control events, not
  P3.3 business-audit events.
- Deliberately unsupported: arbitrary/executable deduction formulas, automatic
  averaging of samples, unsupported policy types, multi-product truckload
  allocation without explicit basis, universal moisture/katoti thresholds,
  purchase receipts/inventory/lots/payments/AP/GL/tax/settlement, lab/hardware
  integration, workflow engines, fleet management.
- P3.4 must enforce current eligibility, stable references, duplicate
  consumption prevention, supersession/void detection, concurrent invalidation
  recheck, and immutability after receipt creation.

### J. Git state

Starting commit `cf13686` on `main`. Implementation commits:
- `c970010` docs(remediation): record P3.3 repository inspection report
- `80a98d8` feat(procurement): add P3.3 deterministic quality deduction engine
- `a40104a` feat(procurement): add P3.3 quality schema, services, and API
- `d4702f1` test(procurement): add P3.3 integration and PostgreSQL concurrency coverage
- `845cbfe` feat(procurement): export P3.3 facade symbols
- `be53e8b` docs(procurement): document P3.3 model, policies, lifecycles, and handoff
- `5effd7f` test(architecture): pin 0038 migration to frozen-literal contract
- `f62fbaa` fix(procurement): flush inspection evidence before readiness; stabilize create idempotency
- `681fe2f` fix(procurement): canonicalize evaluation snapshot numeric scale
- `688efd3` docs(remediation): record P3.3 CI-green evidence and READY FOR INDEPENDENT REVIEW
- `40390a6` docs(remediation): record P3.3 verification findings and proposed fixes
- `b8fdd33` fix(procurement): require active quality documents for new evaluations
- `8dfe2a8` fix(procurement): allow draft retire to clear policy-retirement deadlock
- `b14ae59` fix(procurement): validate inspection product against PO and contract lines
- `d89cc41` fix(procurement): report specification requirement count on get/approve/activate
- `37089b4` fix(procurement): block parameter deactivation while referenced by active specs
- `0e971ea` fix(procurement): include finalized requires_review decisions in review queue
- `1cf4293` fix(procurement): deactivate authoritative quality decision when ticket is voided
- `ebbdef8` fix(procurement): include retire reason in quality audit metadata
- `54a02ad` fix(procurement): support explicit product resolution for visits without product reference
- `0e04436` fix(procurement): add DB immutability and append-only quality evidence guards (migration 0039)
- `fb68324` fix(procurement): snapshot measurement provenance and sample selection reason
- `2fd01a1` fix(procurement): explicit reinspection term adoption and conditional approver metadata
- `68dd019` fix(procurement): translate flush-time quality integrity errors
- `af19e8d` docs(procurement): document bounded quality model and explicit boundaries
- `803db35`, `fdb2f46`, `edde357`, `d917b32`, `86b5e55`, `fd37de6` test/fix coverage + trigger/void corrections
- `92baaae` fix(procurement): allow evaluated source reinspection replacement draft under unique index (migration 0040)

Current branch `main`, tracking `origin/main`; pushed through `92baaae` plus the
final remediation-evidence documentation commit.
Remaining uncommitted changes are unrelated pre-existing user changes only.

### K. Acceptance assessment

- [x] Repository/specs inspected; P3.1/P3.2 integration verified.
- [x] Quality specifications/parameters implemented; versions preserve history.
- [x] Inspections/samples/observations with provenance; originals preserved.
- [x] Deterministic policy selection and evaluation; exact moisture/impurity
      strategies with explicit bases; composition and duplicate prevention;
      physical net load unchanged; quality-adjusted quantity separate.
- [x] Missing observations prevent finalization; acceptance/rejection/conditional/
      requires-review lifecycle and controlled audited override.
- [x] Reinspection preserves prior evidence and single authority; historical
      evaluations reproducible; voided/superseded tickets ineligible; concurrent
      invalidation/finalization handled; idempotency tested.
- [x] Org/branch isolation, P1.2 permissions, P1.4 audit integrated.
- [x] Migrations 0038/0039/0040 upgrade/downgrade; PostgreSQL
      concurrency/integration tests strengthened; existing regression suite
      unchanged except migration-head pin updates justified by forward migrations.
- [x] Full CI pass — CI run `51163424450` on commit `92baaae`: success on
      Python 3.12 and 3.14 / PostgreSQL 17 with 567 unit/architecture, 519
      integration/db, 90 concurrency, 5 legacy-upgrade, marker-union gate
      1171/1171 executed, 0 skipped/xfailed.
- [x] Documentation matches implementation; P3.4 and P3.5 boundaries documented;
      no receipt/inventory/settlement/accounting functionality implemented.

Overall status: **READY FOR INDEPENDENT REVIEW** — implementation complete,
local verification (566 unit/architecture, migration shape, permission parity,
compile, ruff, mypy on P3.3 code — only pre-existing local argon2 import errors
in auth_service.py) and CI run `51070538914` on
commit `681fe2f` (566 unit/architecture, 506 integration/db, 86 concurrency, 5
legacy-upgrade, 1153/1153 marker-union, 0 skipped; Python 3.12 and 3.14 /
PostgreSQL 17) are green. Independent acceptance is not claimed on the author's
behalf. BLOCKED: no.

---

## P3.3 Verification Remediation (2026-12-22)

Independent verification against `PROMPT.md` after CI run `51070538914` found
the following items. Proposed resolution approach recorded before implementation;
status updated as each finding is verified and committed.

| ID | Verification finding | Proposed fix | Status |
|---|---|---|---|
| V1 | New evaluations allowed against retired specification/policy | Active spec/policy required for new evaluations; evaluated inspections finalize from pinned immutable versions; docs/tests updated | FIXED `b8fdd33` |
| V2 | Draft specification cannot be discarded but blocks policy retirement | Draft -> retired allowed for specs/policies with reason; test confirms draft retire clears policy-retirement block | FIXED `8dfe2a8` |
| V3 | Product can contradict linked PO/contract lines when gate expected product set | Resolved/expected product validated against PO and contract lines; test | FIXED `b14ae59` |
| V4 | `requirement_count` reports 0 from get/approve/activate | Count computed in `get_specification`; approve/activate/get tests | FIXED `d89cc41` |
| V5 | Deactivating a quality parameter orphans active/draft specs and blocks observations | Deactivation blocked while referenced by non-retired spec (`quality_parameter_in_use` 409); test | FIXED `37089b4` |
| V6 | Finalized `requires_review` decision invisible to requires-review operational view | `requires_review` view includes pending_review and finalized requires_review decisions; test | FIXED `0e971ea` |
| V7 | Ticket void leaves quality decision `is_authoritative=true` | P3.2 ticket void locks and deactivates authoritative decision in same transaction; Scenario I + concurrency tests; lookup fixed in `fd37de6` | FIXED `1cf4293` |
| V8 | Spec/policy retire reason missing from audit metadata | Retire reason included in spec/policy retire audit metadata; test | FIXED `ebbdef8` |
| V9 | Quality model breadth (mass impurity, units/dimension/product categories/parameter revision) | Deliberate bounded percentage-point model and unsupported-kind rejection documented in README/OPEN-ISSUES/getting-started | FIXED `af19e8d` |
| V10 | Missing packaging evidence returns 422 rather than review; tare not P2.3-UoM | Fail-closed 422 packaging-evidence behavior and canonical-KG tare convention explicitly documented | FIXED `af19e8d` |
| V11 | Evaluation snapshot lacks original loaded/empty measurement evidence; selection reason only in audit | Migration 0039 adds `designated_sample_reason`; evaluation inputs include loaded/empty weight/unit/factor/canonical snapshots and designation reason; tests | FIXED `fb68324`, `0e04436` |
| V12 | No explicit operation/procedure to adopt revised contract terms on existing inspection | Reinspection accepts explicit active `specification_id` to adopt revised terms; documented void+new alternative; test | FIXED `2fd01a1` |
| V13 | Unknown product on unscheduled visit cannot be explicitly resolved | Explicit active goods product/variant accepted on inspection creation only when visit has no product reference; test | FIXED `54a02ad` |
| V14 | Override/conditional acceptance lacks approver metadata/SoD definition | Conditional approval records approver/timestamp; inherited no-SoD rule documented; conditional test updated | FIXED `2fd01a1`, `af19e8d` |
| V15 | Approved spec/policy/requirement immutability is application-only | Migration 0039 DB triggers enforce spec/policy/parameter immutability, draft-only requirements, append-only samples/evaluations/deductions, restricted observation/decision deactivation; integration trigger tests | FIXED `0e04436` |
| V16 | Flush-time `IntegrityError` paths not translated | `_flush_translated` maps flush constraint failures to domain errors in sample/observation/correction/evaluation/reinspection handlers | FIXED `68dd019` |
| V17 | Test coverage gaps (unit rounding/lifecycle, integration void/submit-review/retire/requirements/pagination/auth, concurrency evaluation/finalization-vs-reinspection/policy-retirement) | Added rounding-half-even unit test; integration void/submit/retire/requirement/pagination/protection/auth/cross-org/negative-adjustment/reproducibility tests; concurrency evaluation, finalization-vs-reinspection, policy-retire-vs-approval, late-conflict rollback tests; migration head pins updated; migration 0040 index predicate fixed | FIXED `803db35`, `fdb2f46`, `edde357`, `d917b32`, `86b5e55`, `fd37de6`, `92baaae` |
| V18 | Inherited limitations (ADR-029 branch grant provisioning, pre-handler auth audit, free-text contract terms) | Boundaries kept explicit and consistent in README/OPEN-ISSUES/getting-started/REMEDIATION | FIXED `af19e8d` |


### P3.3 verification remediation verification (2026-12-23)

- Local checks after fixes: `ruff check` and `ruff format --check` clean;
  migration shape checks for 0038/0039/0040 pass; full local
  `pytest tests/unit tests/architecture -q -m 'not db'` → **567 passed**;
  mypy clean on P3.3 (only pre-existing local missing-argon2 errors in
  `auth_service.py`); OpenAPI smoke test 34 quality paths and inspection
  response includes `designated_sample_reason`.
- Intermediate CI failures during remediation were investigated and fixed:
  - Run `51159385837` (commit `d917b32`/`86b5e55`): 2 integration failures —
    ticket void used inspection-scoped decision lookup (`get_for_update`) instead
    of ticket-authoritative lookup, so decision stayed authoritative; trigger
    probe updated to use privileged role for append-only tables. Fixed in
    `fd37de6` and test updates.
  - Run `51161431162` (commit `fd37de6`): 2 concurrency failures — the active
    inspection unique index prevented a pre-finalization reinspection draft
    beside an evaluated source, and the synthetic rollback fixture inserted the
    decision before flushing its inspection. Fixed by forward migration `0040`
    narrowing the index predicate to in-progress states and flushing the fixture
    inspection first (`92baaae`).
- **Final authoritative CI run:** `51163424450` on commit `92baaae` —
  **SUCCESS** on both Python 3.12 and 3.14 / PostgreSQL 17: **567**
  unit/architecture, **519** integration/db, **90** concurrency, **5**
  legacy-upgrade, marker-union gate **1171/1171** executed, 0 skipped/xfailed
  (format, lint, mypy, import-linter, bandit, dependency audit,
  least-privilege role probe, fresh/mid-revision/populated migrations, OpenAPI
  export all passed). Migration head is now **0040**.
- Remaining documented boundaries after remediation: percentage-only bounded
  quality model (no mass-basis impurity/units/product categories/parameter
  revision); missing packaging evidence fails closed with 422 rather than
  synthesizing a zero adjustment; packaging tare is canonical KG per package;
  P1.2 has no separation-of-duties policy (dedicated override capability,
  reason, preserved recommendation, approver metadata, audit trail); ADR-029
  branch grant provisioning deferred; pre-handler auth denials are platform
  audit events; free-text P3.1 contract terms are not executable and revised
  terms require explicit reinspection specification adoption or void+new
  inspection.
- Overall status remains **READY FOR INDEPENDENT REVIEW**; no known unresolved
  code-fixable P3.3 verification findings remain. Independent acceptance is not
  self-claimed.

---

## P3.4 Paddy Receiving & Purchase Receipts (2026-12-23)

### Step A — Repository reconnaissance and proposed implementation

Inspected: AGENTS.md, PROMPT.md, Phase 0 architecture (P0.1 D5/D6/D7/D10,
P0.3 D6, ADR-007/ADR-009/ADR-014/ADR-026), Phase 1/2 docs, P3.1/P3.2/P3.3
documentation and implementation, migration history 0036-0040, permissions,
audit catalogue, least-privilege provisioning, and integration/concurrency/CI
conventions.

Key findings and decisions (recorded before implementation):

1. **Inventory module gap (approved architecture, not yet built).** ADR-007 and
   P0.3 D6 approve a hybrid append-only `inventory.stock_movement` ledger plus
   transactional `inventory.stock_balance`, with lots and stock transactions,
   but no `inventory` module or schema exists in the repository. P3.4 requires
   authoritative inventory movements and lot traceability. Decision: implement
   the minimal approved inventory receiving subset as a new `inventory` module
   and schema (migration 0041): `inventory.lot`, `inventory.stock_transaction`,
   `inventory.stock_movement`, `inventory.stock_balance`, with a public facade
   service called by the procurement receipt handler in the same transaction.
   No parallel stock ledger; procurement never writes inventory tables directly.
2. **Physical vs commercial quantity.** Receipt `physical_quantity` =
   `inventory_quantity` = P3.2 finalized ticket canonical KG net load (scale 12).
   `quality_adjusted_quantity` is copied from the pinned P3.3 evaluation and is
   preserved in an immutable `quality_snapshot` (decision/evaluation/outcome/
   policy versions/deduction lines). Quality deductions never reduce physical
   inventory posted; no P3.3 policy is re-evaluated at receipt time.
3. **Source consumption / partial receipts.** A single physical truckload has one
   finalized ticket and one authoritative quality decision. Partial receipts
   against a single physical load are NOT supported (no invented split model):
   at most one active (`draft`/`posted`) receipt per ticket and per authoritative
   decision, enforced by partial unique indexes plus handler checks. Drafts do
   not consume commitment quantity; cancellation/reversal releases the source for
   a corrected receipt. A procurement commitment may have multiple deliveries
   across different tickets; received quantity is computed live from posted
   receipts (reversed receipts excluded), so no mutable counter can drift.
4. **Procurement line resolution and tolerance.** A receipt requires a contract
   and/or approved/issued purchase order commitment. If a PO line is pinned it is
   used; otherwise the unique product-matching PO line (or contract line when no
   PO) is resolved deterministically; ambiguity is rejected. PO line receipt
   limit is ordered quantity converted to canonical KG using its snapshotted
   mass factor. Contract line limit is contracted quantity plus the approved
   contract-line tolerance percent, converted to KG. When both exist, both
   limits are enforced. Drafts do not reserve quantity; posting revalidates and
   locks rows.
5. **Destination and lot.** Warehouse and storage location are explicit on the
   receipt (no silent default). Warehouse must be active in the same branch;
   location must be active with derived `effective_status=active`, same
   warehouse/org, a leaf material-holding type, and a receiving-compatible
   purpose. One lot is created per posted receipt (`LOT-<receipt_number>`) with
   immutable origin/provenance/ownership/custody/stage/condition; different
   supplier/quality/procurement evidence is never merged.
6. **Lifecycle and reversal.** Receipt lifecycle: `draft -> posted`,
   `draft -> cancelled`, `posted -> reversed` (terminal cancelled/reversed).
   Draft edits are limited to destination/receipt_date/notes. Posted receipts
   are immutable. Reversal requires a reason, creates a compensating inventory
   movement in the same transaction, preserves original rows, and is refused if
   inventory availability is insufficient or reserved (downstream consumption
   protection). Duplicate reversal is prevented by state + unique movement
   source key + idempotency.
7. **Upstream invalidation and locking.** Receipt create/posting lock in order:
   receipt (when existing) -> gate entry -> weighbridge ticket -> quality
   inspection -> decision -> procurement PO/contract (with contract allocation
   advisory lock) -> lines -> inventory lot/balance. Upstream eligibility
   revalidates finalized/non-voided ticket and active evidence, finalized
   inspection, authoritative decision with eligible outcome (accepted or
   explicitly approved conditionally_accepted), evaluation/ticket quantity
   agreement, commitment status/supplier/product/branch agreement, and remaining
   quantity. Posting racing ticket void/decision supersession is serialized on
   gate/ticket/inspection locks. A later upstream void does not rewrite a posted
   receipt; history stays immutable and explicit reversal is required.
8. **Persistence / migration.** New migration 0041 (forward only; no edits to
   0036-0040) creates `inventory` schema/tables and
   `procurement.purchase_receipt`, extends `document_sequence` with
   `purchase_receipt`, adds 6 frozen permission seeds
   (`procurement:purchase_receipts.read/create/update/post/cancel/reverse`;
   registry total 125), database immutability/append-only triggers, composite
   tenant/branch FKs, quantity/status checks, active-source uniqueness, and
   inventory source-movement uniqueness.
9. **API / permissions / audit.** Endpoints: create draft from
   `quality_inspection_id` + explicit warehouse/location; list/get with bounded
   filters; update draft; post; cancel draft; reverse posted. Requests forbid
   unknown fields; protected quantities/status/actors/source ids are absent.
   Idempotency keys supported for create/post/cancel/reverse with conflict
   detection. Audit events: `procurement.purchase_receipt.created/updated/
   posted/cancelled/reversed` with source ids, status transition, quantities,
   lot/movement/transaction ids, and reasons. Least-privilege role provisioning
   extended with `inventory` schema/tables.
10. **Procurement received-quantity tracking.** Contract/PO line read views
    expose additive `received_quantity_kg` and `remaining_receivable_quantity_kg`
    computed from posted receipts; receipt list/detail exposes preserved source
    and inventory links for forward/reverse traceability.

Implementation sequence status:

| Step | Scope | Status |
|---|---|---|
| P3.4-01 | Reconnaissance + design record | FIXED `c90548b` |
| P3.4-02 | Inventory domain/persistence/migration + unit tests | FIXED `848d9b0` |
| P3.4-03 | Purchase receipt domain/persistence/migration + unit tests | FIXED `48c310b` |
| P3.4-04 | Receipt commands (create/update/cancel/post/reverse) + inventory facade | FIXED `48c310b` |
| P3.4-05 | Receipt queries/API/schemas + received-quantity tracking | FIXED `48c310b` |
| P3.4-06 | Integration/PostgreSQL concurrency/idempotency/rollback/auth tests | FIXED `48c310b`, `032eb5f` (CI PostgreSQL verified) |
| P3.4-07 | Least-privilege provisioning, architecture/schema parity, docs/handoff | IMPLEMENTED (this docs commit; CI pending) |


### P3.4 implementation handoff (2026-12-23)

#### Implementation summary

- **What was implemented:** P3.4 paddy receiving and purchase receipts. A
  finalized, non-voided P3.2 weighbridge ticket plus a finalized authoritative
  P3.3 quality decision (`accepted` or explicitly approved
  `conditionally_accepted`) and an approved/issued procurement commitment can
  produce a draft purchase receipt. Posting creates one traceable inventory lot
  (`LOT-<receipt_number>`), stock transaction, stock movement, and balance
  through the new minimal `inventory` module facade in the same transaction,
  posts the physical canonical KG net load, preserves the P3.3 quality-adjusted
  commercial quantity and policy/deduction snapshot separately, updates receipt
  status, and audits atomically. Draft cancellation has no inventory effect;
  posted reversal creates a compensating negative movement, preserves original
  rows, and fails closed when inventory is unavailable/reserved.
- **Main files/modules changed:** new `backend/src/pyrb/modules/inventory/`
  (facade, domain rules/errors, infrastructure models/repositories, application
  receiving/queries/DTOs, README); procurement additions
  `domain/receipt_rules.py`, `infrastructure/receipt_models.py`,
  `infrastructure/receipt_repositories.py`,
  `application/commands/receipts.py`, `application/receipt_queries.py`, DTO/
  query/API schema/route/facade/permission/error/audit additions, org facade
  `get_warehouse`, migration `0041_procurement_purchase_receiving.py`, least-
  privilege provisioning, architecture/schema-parity/test updates.
- **Receipt lifecycle:** `draft -> posted`, `draft -> cancelled`,
  `posted -> reversed`; cancelled/reversed terminal. Draft edits limited to
  destination warehouse/location, receipt date, notes. One active
  (`draft`/`posted`) receipt per ticket and per authoritative decision via
  partial unique indexes + handler checks; cancelled/reversed releases the
  source for a corrected receipt. Partial receipt of one physical load is not
  supported; multiple deliveries against a commitment are supported.
- **Quantity semantics:** `physical_quantity = inventory_quantity` = P3.2
  canonical KG net load (scale 12); `quality_adjusted_quantity` = pinned P3.3
  evaluation result. Quality deductions are never recalculated at receiving and
  never reduce physical inventory. PO line receipt limit = ordered quantity ×
  snapshot mass factor (strict, no invented PO tolerance); contract line limit
  = contracted quantity × snapshot mass factor × approved
  `(1 + quantity_tolerance_percent/100)`; both enforced when both lines exist.
  Comparisons are exact Decimal context 28; display quantization is half-even
  scale 12. Drafts do not reserve commitment quantity.
- **Inventory posting behavior:** one new lot per posted receipt with immutable
  supplier/product/origin/ownership/custody/stage/condition; stock transaction
  type `purchase_receipt`; positive movement line quantity in canonical KG;
  stock balance created/updated in same transaction; append-only/immutability
  triggers; unique movement source key and `NULLS NOT DISTINCT` balance key.
- **Procurement progress:** live sum of posted receipt `physical_quantity` per
  PO line and contract line (reversed/cancelled excluded); additive
  `received_quantity_kg` and `remaining_receivable_quantity_kg` on contract/PO
  line read views and responses.

#### Database changes

- **Migration:** `0041` (`0041_procurement_purchase_receiving.py`, revises
  `0040`). Creates schema `inventory` and tables `inventory.lot`,
  `inventory.stock_transaction`, `inventory.stock_movement`,
  `inventory.stock_balance`; creates `procurement.purchase_receipt`; extends
  `procurement.document_sequence` with `purchase_receipt`; seeds 6 frozen
  permission literals (`procurement:purchase_receipts.{read,create,update,post,
  cancel,reverse}`; registry total 125); creates immutability/append-only
  triggers and `purchase_receipt_guard`.
- **Constraints/indexes:** composite org/branch FKs across procurement, mdm,
  org, iam, and inventory; receipt quantity/status/snapshot/commitment/terminal
  checks; unique receipt number, active ticket/decision partial unique indexes;
  inventory lot origin/code uniqueness; movement transaction sequence and
  source/kind uniqueness; balance key uniqueness with NULLS NOT DISTINCT;
  lookup/progress indexes; stock balance non-negative/reserved checks.
- **Upgrade verification:** migration shape check passed locally
  (`scripts/assert_migration_shape.py`, lines <=100, no implicit concatenation,
  frozen literals). ORM constraint/index names for new and existing quality
  tables were checked against 0038-0041 SQL. Fresh/downgrade/upgrade and
  populated legacy upgrade execution remain pending real PostgreSQL/CI; not
  claimed as verified.

#### Transaction and concurrency evidence

- **Transaction boundary:** one command handler = one transaction; procurement
  receipt handler owns commit. Inventory facade services (`receive_purchase_lot`,
  `reverse_purchase_lot`) never commit/begin/roll back; lot, transaction,
  movement, balance, receipt status, source revalidation, idempotency record,
  and audit event commit or roll back together.
- **Lock acquisition order:** receipt (existing) → gate entry → weighbridge
  ticket → quality inspection → quality decision → purchase order → contract
  allocation advisory lock → contract → inventory balance. Draft creation locks
  gate/ticket/inspection/decision/commitment but no receipt; draft update/cancel
  lock receipt; posting locks receipt then upstream; reversal locks receipt then
  inventory balance.
- **Duplicate prevention:** partial unique indexes on active receipt per ticket
  and decision; unique receipt number; inventory lot origin/code unique keys;
  stock transaction source unique key; stock movement source/kind unique key;
  stock balance key unique index; handler pre-checks for clear domain errors.
- **Idempotency:** create/post/cancel/reverse accept optional `Idempotency-Key`
  using `procurement.idempotency_record`; same key/payload returns existing
  receipt; different payload returns `409 procurement.idempotency_conflict`;
  retry after commit and concurrent identical post return same receipt and one
  movement.
- **Concurrency tests authored (real PostgreSQL, barrier-synchronized):**
  concurrent post same draft (one success/one `receipt_not_draft`); concurrent
  identical-key post (both return same receipt, one movement); concurrent
  receipt creation same source (one success/one `receipt_duplicate`);
  concurrent last-remaining commitment consumption (one success/one
  `receipt_exceeds_remaining`, one movement); concurrent reversal (one
  success/one `receipt_not_posted`, two movements net zero); posting racing
  ticket void (void succeeds; post either succeeds atomically or rejects
  `ticket_not_eligible`, with no partial state). **Execution status: pending
  PostgreSQL/CI; not locally runnable in Termux.**
- **Rollback tests authored:** post fails after inventory staging (audit
  failure) → receipt remains draft, no lot/movement/balance/posted audit; create
  fails after receipt staging → no receipt; reverse fails after reversal staging
  → receipt remains posted, balance unchanged, no reversal movement/transaction.
  Also database immutability/append-only trigger and duplicate-movement unique
  key probes authored. **Execution status: pending PostgreSQL/CI.**

#### Authorization and isolation

- **Permissions added (6):** `procurement:purchase_receipts.read`,
  `.create`, `.update`, `.post`, `.cancel`, `.reverse` (organization-scoped,
  seeded by 0041, registry total 125). Route dependencies and service handlers
  both enforce capabilities.
- **Tenant-scoping approach:** every query/mutation org-scoped; foreign receipt
  lookup 404; foreign quality inspection 404; foreign/inactive warehouse/location
  rejected with non-leaking 422; cross-tenant list filtering scoped to caller
  org; composite org/branch FKs at database level. Posting/reversal use
  authenticated `context.user_id`; client-supplied protected fields rejected by
  strict request schemas.
- **Cross-tenant test coverage authored:** unauthorized read-only post/patch/
  cancel/reverse; poster lacking create/reverse; foreign receipt GET 404;
  foreign source inspection 404; foreign warehouse/location rejection; own-org
  list exclusion; spoofed `organization_id`/`status`/`physical_quantity` rejected
  422. **Execution status: pending PostgreSQL/CI.**

#### Testing

- Local commands executed and results:
  - `ruff check backend/src backend/tests scripts/provision_ci_roles.py` — pass.
  - `ruff format --check backend/src backend/tests scripts/provision_ci_roles.py` — 426 files formatted.
  - `python scripts/assert_migration_shape.py .../0041_...py ...` — pass.
  - `python -m mypy` — 5 pre-existing local errors only (missing `argon2` in
    `iam/application/auth_service.py`); no P3.4 errors.
  - `python -m pytest tests/unit tests/architecture -q -m 'not db'` — **584
    passed** (includes 17 new P3.4 unit tests).
  - `python -m bandit -r src -lll` — no issues.
  - OpenAPI smoke (`create_app().openapi()` with local argon2 stub) — 5
    purchase-receipt paths exposed; line progress fields present.
- New tests authored (not locally executable without PostgreSQL):
  - `backend/tests/integration/procurement/test_receipts.py` — happy path +
    lot/movement/balance/progress/audit; commercial-vs-physical distinction;
    maund conversion and remaining quantity; contract tolerance; eligibility
    failures (pending/rejected/voided/superseded quality, cancelled commitment,
    missing commitment, invalid/cross-tenant warehouse/location, tampered
    supplier/material, draft revalidation); lifecycle/update/cancel/repost/
    reversal/idempotency/conditional acceptance; authorization/isolation/
    spoofing; DB immutability/append-only/duplicate movement; rollback
    boundaries.
  - `backend/tests/concurrency/test_procurement_receiving_concurrency.py` — six
    PostgreSQL barrier races listed above.
  - `backend/tests/unit/inventory/test_inventory_rules.py`,
    `backend/tests/unit/procurement/test_receipt_rules.py` — pure rule tests.
  - Updated `test_permission_registry.py`, `test_provision_ci_roles.py`,
    `test_migration_history.py`, `test_import_expiration_migration.py`,
    `test_schema_parity.py` (now includes quality + receipt + inventory tables).
- **CI status:** NOT RUN for P3.4; PROMPT.md section 20 prohibits pushing
  changes without explicit authorization, and local Termux has no PostgreSQL.
  Therefore integration, concurrency, migration, least-privilege provisioning,
  schema-parity, and full CI evidence are **pending**, not claimed green.
- **Tests not executed locally and why:** all `db`/`integration`/`concurrency`/
  `legacy_upgrade` tests require PostgreSQL 17 (unavailable in Termux); CI must
  run them before P3.4 can be marked FIXED/complete.

#### Remaining limitations

- **Deferred by approved scope:** P3.5 settlement/payments/AP/GL/tax,
  inventory issues/transfers/reservations/counts/adjustments/production/sales/
  valuation, workflow engines, hardware integration, branch-level grant
  provisioning (ADR-029 / D12 B3).
- **Architectural decision recorded:** minimal `inventory` module/schema was
  implemented because ADR-007/P0.3 D6 approve it but no implementation existed;
  it is bounded to the P3.4 receiving/reversal subset. `stage_code='paddy'` and
  `condition_code='unrestricted'` are P3.4 purchase-receipt defaults.
- **Known scope limitations (not defects):** partial receipt of a single
  physical load is unsupported; one active receipt per ticket/decision; PO line
  receipts strict ordered quantity while contract line uses approved P3.1
  tolerance; one lot per receipt; destination purpose limited to
  receiving/storage/staging/other leaf locations; later upstream ticket void
  after posting does not rewrite posted receipt (explicit reversal required).
- **Verification blockers:** PostgreSQL/CI evidence, least-privilege role
  provisioning execution, fresh/downgrade/upgrade/populated migration runs,
  schema parity, integration/concurrency suites, and independent owner review
  are pending. P3.4 is **IMPLEMENTED locally, NOT FIXED/COMPLETE**.

#### Git evidence

- `c90548b` — docs(remediation): record P3.4 reconnaissance and proposed implementation
- `848d9b0` — feat(inventory): add minimal P3.4 receiving inventory schema and services
- `48c310b` — feat(procurement): add P3.4 purchase receipts, posting, reversal, and tests
- `0aefb8c` — docs(remediation): record P3.4 implementation handoff and pending CI evidence
- `b97db9b` — fix(procurement): keep receipt create idempotency stable for default receipt date
- No push was performed (PROMPT.md section 20 prohibits pushing without explicit authorization).
- Current branch `main`; unrelated pre-existing working-tree changes remain
  preserved and uncommitted (`.gate-logs/*`, `.gitignore`, 0030/0031
  migrations, unrelated `scripts/*`, untracked `AGENTS.md`, `PROJECT_GUIDE.md`,
  `PROMPT.md`).

---

## P3.4 Verification Remediation (2026-12-23)

Verification against `PROMPT.md` after local P3.4 implementation found the
following items. Proposed fixes are recorded before implementation; status
updated as each finding is verified and committed. CI verification is
authorized.

| ID | Verification finding | Proposed fix | Status |
|---|---|---|---|
| P3.4-V1 | Gate-entry-level double receipt via ticket void/replacement | Active-receipt-per-gate partial unique index (migration 0042) + handler check + replacement-ticket regression test; reversal releases gate | FIXED `f66ded2` |
| P3.4-V2 | Gate expected product/variant not revalidated at receipt time | Gate expected product/variant compared with inspection product/variant; tamper regression test | FIXED `aa9b928` |
| P3.4-V3 | Draft receipt_date update does not revalidate contract window | Changed draft receipt_date revalidated against contract status/branch/effective-expiry window; regression test | FIXED `054b57b` |
| P3.4-V4 | DB constraints missing destination/branch and owner/custody consistency | Migration 0043 adds destination/location-warehouse-branch triggers, inventory location-branch triggers, and owner/custody CHECK constraints; regression tests | FIXED `42acf77` |
| P3.4-V5 | API traceability read surface incomplete for lot/movement reverse trace | Receipt detail now includes lot_code and inventory movement rows; list filters by lot/transaction/movement id enable reverse trace; regression test | FIXED `e0959d6` |
| P3.4-V6 | Commitment cancellation after posted receipts not guarded | PO/contract cancellation blocked while posted receipts exist (new errors); reversal required; regression tests; explicit close remains manual and receipt-preserving | FIXED `1274690` |
| P3.4-V7 | Later ticket void/decision supersession not surfaced on posted receipt | Receipt views/responses expose computed source_ticket_status, quality_decision_authoritative, source_evidence_valid; regression test confirms posted history remains immutable | FIXED `6b15b3b` |
| P3.4-V8 | Inventory rebuild/reconciliation gap from approved architecture | Inventory facade adds verify_stock_balances drift check and rebuild_stock_balances from append-only ledger; integration test | FIXED `a3fc840` |
| P3.4-V9 | Test coverage gaps (concurrency, eligibility, quantity boundaries, idempotency conflicts, auth/lifecycle assertions) | Added concurrency tests for post-vs-reinspection, post-vs-PO-cancel, identical-key reversal; integration tests for pending review/invalid gate/incomplete ticket/inactive warehouse, exact tolerance boundary, idempotency conflicts, spoof/lot/quantity rejection, draft-cancel inventory, rollback progress, unrelated tenant, duplicate lot constraint | FIXED `17feb83` |
| P3.4-V10 | Docs/evidence + CI verification | Docs/handoff updated; CI run `51273931076` on `032eb5f` green on Python 3.12/3.14 + PostgreSQL 17; intermediate CI failures fixed in `f06407d`, `032eb5f` | FIXED `032eb5f` |


### P3.4 verification remediation CI evidence (2026-12-23)

- **Final code/verification CI run:** `51273931076` on commit `032eb5f` —
  **SUCCESS** on both Python 3.12 and 3.14 / PostgreSQL 17:
  - 584 unit/architecture
  - 547 integration/db
  - 99 concurrency
  - 5 legacy-upgrade (populated 0010 + data -> head)
  - marker-union gate **1225/1225** executed, 0 skipped/xfailed
  - format, lint, mypy, import-linter, bandit, dependency audit,
    least-privilege role probe, fresh migration upgrade/downgrade/upgrade,
    mid-revision upgrade, populated legacy upgrade, OpenAPI export all passed.
- Intermediate CI failures during remediation were investigated and fixed
  transparently:
  - Run `51270663317` on `43e3015`: integration tests hit PostgreSQL connection
    slot exhaustion from unclosed TestClient engines in the new receipt tests,
    plus four test/code corrections (gate duplicate error precedence, scoped
    rollback assertions, nested receipt movement schema conversion, updated
    supplier/material tamper expectation). Fixed in `f06407d`.
  - Run `51272358301` on `f06407d`: one remaining unscoped rollback assertion
    still counted other tests' inventory lots; scoped to the receipt
    organization in `032eb5f`.
- P3.4 verification findings P3.4-V1..V10 are FIXED with separate commits
  recorded in the remediation matrix above. P3.4 is CI-GREEN after verification
  remediation; independent owner review/acceptance remains pending (not
  self-claimed).

---

## P3.5 Procurement Reconciliation & Settlement Preparation (2026-12-23)

Implementation and verification against the updated `PROMPT.md`. Proposed
design/fixes are recorded before implementation; status updated as each step is
verified and committed. P3.5 stays in the existing `procurement` module/schema
with migration `0044`; no payments, AP/GL, journal, tax execution, or Phase 4.

### Reconnaissance findings (source-of-truth state)

- P3.1 owns contract/PO pricing snapshots (`unit_price`, `price_basis_quantity`,
  `price_basis_unit_factor_snapshot`, `unit_factor_snapshot`, currency) and
  contract revisions. Contract lines may be amended (allocation advisory lock
  then contract row); PO lines are fixed after draft. Approved contract/PO
  statuses and linked-commitment consistency are enforced by P3.1.
- P3.2 finalized tickets own canonical KG net load. P3.3 authoritative
  accepted/conditionally-accepted decisions own the pinned quality-adjusted
  commercial quantity and deduction lines. P3.3 creates no payable.
- P3.4 posted receipts own authoritative receiving: `physical_quantity =
  inventory_quantity` and separate `quality_adjusted_quantity`, with pinned
  `quality_snapshot` (decision, evaluation, specification, deduction lines).
  Posted receipts are immutable; reversal/void/supersession are invalidation
  evidence. Draft/cancelled/reversed receipts are not completed receiving.
- Existing infrastructure: org-scoped IAM permissions, same-transaction
  `audit.event` with central catalogue, `procurement.idempotency_record`,
  `procurement.document_sequence`, RFC 9457 `procurement.*` coded errors,
  composite org/branch FKs, and PostgreSQL real-DB integration/concurrency CI.

### P3.5 design decisions (bounded; no invented commercial policy)

- **Granularity:** one reconciliation targets exactly one commitment scope:
  a purchase order (`scope_type='purchase_order'`), or a contract only for
  direct contract receipts with no PO (`scope_type='contract'`,
  `purchase_order_id IS NULL`). A receipt with a PO belongs to that PO scope;
  a receipt with contract and no PO belongs to its contract scope. This avoids
  overlapping payable scopes. Contract-level and supplier-level summaries are
  read-only drill-down projections; they never create duplicate obligations.
- **Lifecycle:** `draft -> calculated -> approved`; `draft/calculated ->
  cancelled`; `approved -> superseded` (explicit operation creating a linked
  new draft). Approved snapshots are immutable; calculations are append-only
  snapshots with version numbers. Source evidence change before approval is
  detected by a canonical source fingerprint and blocks approval as stale.
- **Quantity semantics (all canonical KG separately preserved):** contracted
  quantity, allowed quantity (PO strict ordered quantity or contract contracted
  x snapshot factor x approved P3.1 tolerance), weighed ticket quantity,
  inspected quantity, accepted physical quantity, posted inventory quantity,
  commercial payable quantity (approved P3.3 quality-adjusted quantity exactly
  once), quality deduction quantity, remaining contractual quantity,
  outstanding quantity, over-received quantity, reversed receipt quantity.
  Inventory and physical quantities are never rewritten.
- **Pricing:** reuse the P3.1 line pricing model (`quantity * unit_factor /
  price_basis_unit_factor / price_basis_quantity * unit_price`, Decimal context
  28, one final `ROUND_HALF_EVEN` money quantization at scale 2). Applied price
  is the PO line when linked, else the contract line. If both lines exist and
  differ in price basis/price, surface a blocking `contract_price_mismatch`
  discrepancy rather than guessing. Non-mass dimensions fail closed.
- **Quality:** use the posted receipt's pinned P3.3 `quality_adjusted_quantity`
  and deduction snapshot exactly once; never re-run quality formulas. Later
  ticket void/decision supersession is surfaced as a blocking source-evidence
  discrepancy; posted receipt history is untouched.
- **Discrepancies:** immutable calculation evidence with status
  `open`/`resolved`/`superseded`; resolution requires reason, actor, timestamp,
  optional evidence reference, preserves severity/history, and cannot alter
  source evidence. Blocking categories (over-receipt beyond allowed tolerance,
  contract price mismatch, invalid/inconsistent source/quality/receipt evidence,
  supplier/currency/product mismatch, invalid unit conversion, missing pricing)
  prevent approval and settlement preparation. Warning categories (under-receipt,
  over-receipt within approved tolerance) remain visible. Recalculation
  supersedes prior open discrepancies and preserves prior snapshots.
- **Settlement preparation:** proposed payable obligation only, linked to an
  approved reconciliation snapshot; statuses `prepared`/`cancelled`; explicit
  cancellation requires reason (no silent mutation on supersession); idempotent
  preparation and one active prepared record per reconciliation/calculation;
  cross-reconciliation active obligation for the same scope is blocked until
  explicitly cancelled. No payment/paid/settled status exists.
- **Concurrency:** calculation/approval lock reconciliation, then relevant
  receipts (ordered), upstream gate/ticket/inspection/decision rows, commitment,
  contract allocation advisory lock and contract row — matching P3.4 order to
  avoid deadlocks. Discrepancy resolution locks discrepancy row; settlement
  preparation locks reconciliation plus scope advisory lock.
- **Authorization:** new org-scoped capabilities for reconciliation read/create/
  calculate/resolve/approve/cancel/supersede and settlement preparation
  read/prepare/cancel; reuse existing P3.1–P3.4 capabilities. Tenant scoping and
  actor identity come from auth context; no separation-of-duties rule exists in
  P1.2, so none is invented.
- **Taxes/AP/GL:** no tax rates, withholding, payments, supplier balance, AP
  ledger, or accounting postings are invented. Supplier summaries explicitly
  report actual payments as not implemented.

### Proposed P3.5 implementation sequence

| ID | Work item | Verification | Status |
|---|---|---|---|
| P3.5-01 | Reconnaissance, design decisions, proposed plan recorded | Git/docs check | FIXED `f0509a5` |
| P3.5-02 | P3.5 domain rules/errors/calculation engine + unit tests | 19 unit tests + ruff + mypy | FIXED `b553867` |
| P3.5-03 | P3.5 ORM models + migration 0044 (tables/constraints/indexes/guards/permissions/document types) + schema parity/head pins | Migration shape + non-db tests + ruff + mypy; schema parity/migrations CI verified | FIXED `8037d6f` |
| P3.5-04 | Reconciliation/settlement command handlers + idempotency, locking, audit, stale detection | Source fingerprint/staleness, locking, idempotency, audit, unit validation; commits `e0bf4de`, `75e55bf`, `8ccd5c9`, `de9f4f8`; CI verified | FIXED `e0bf4de` |
| P3.5-05 | Queries/DTOs/API schemas/routes + audit catalogue/facade exports | 15 paths exposed; OpenAPI/architecture/route auth/ruff/mypy pass; commits `d1fb382`, `ddbff0f`; CI verified | FIXED `d1fb382` |
| P3.5-06 | Real-PostgreSQL integration + concurrency + rollback + auth/tenant tests | 17 integration + 9 concurrency tests (`084194c`, `0e5a8c7`, `9055886`, `f23064a`); CI PostgreSQL 17 verified | FIXED `f23064a` |
| P3.5-07 | Docs/README/handoff + CI verification + evidence recorded | Docs/handoff updated; CI run `51340488960` on `f23064a` green on Python 3.12/3.14 + PostgreSQL 17 | FIXED `f23064a` |


- P3.5-04 proposed fix: implement reconciliation/settlement command handlers
  (`reconciliations.py`) with target validation, source fingerprinting, locking,
  idempotency, audit, discrepancy resolution, approval gating, supersession,
  and idempotent settlement preparation/cancellation; plus repository helpers.

- P3.5-05 proposed fix: add read DTOs/queries (breakdown, discrepancy list,
  calculation history, settlement views, supplier summary) and typed P3.5 API
  routes; wire audit catalogue/facade exports; verify architecture/OpenAPI.


### P3.5 implementation summary (2026-12-23)

- **Main files:** `domain/reconciliation_rules.py`, `domain/errors.py`,
  `infrastructure/reconciliation_models.py`,
  `infrastructure/reconciliation_repositories.py`,
  `application/commands/reconciliations.py`,
  `application/reconciliation_queries.py`, `application/dto.py`,
  `api/schemas.py`, `api/routes.py`, `application/permissions.py`,
  `alembic/versions/0044_procurement_reconciliation_settlement.py`,
  `0045_procurement_reconciliation_scope_uniqueness.py`.
- **Reconciliation lifecycle:** `draft -> calculated -> approved`;
  `draft/calculated -> cancelled`; `approved -> superseded` (linked new draft).
  Approved snapshots are immutable; calculations are versioned append-only
  snapshots; recalculation after source change supersedes prior open
  discrepancies while preserving prior evidence.
- **Calculation model:** deterministic engine using Decimal context 28, P3.1
  price basis/factors, one final half-even money quantization to 2dp, canonical
  KG quantities, and a SHA-256 source fingerprint over line pricing snapshots,
  receipt source snapshots, reversed quantities, and contract/PO revision
  metadata. Approval recomputes the fingerprint under locks and rejects stale
  calculations.
- **Quantity semantics (worked example):** contract 10,000 kg; weighed 10,000
  kg; inspected/accepted 10,000 kg; posted inventory 10,000 kg; P3.3 approved
  quality deduction 300 kg; commercial payable 9,700 kg; price PKR 100/kg;
  gross 1,000,000.00; approved quality adjustment 30,000.00; proposed payable
  970,000.00. Inventory balance/movement remains 10,000 kg. Quality deduction
  components are copied from the receipt snapshot once and never re-applied.
  Rounding uses half-even at 2dp on total line amounts; maund conversion test
  (300 maunds at PKR 4,500/maund against 10,000 kg) yields 1,205,653.00.
- **Pricing behavior:** PO line price applies when present; contract line price
  applies for direct contract scope. Differing contract/PO price/basis terms
  produce a blocking `contract_price_mismatch`; non-mass or tampered unit
  snapshots fail closed with `reconciliation_invalid_pricing`. Free-text contract
  terms are not parsed; no additional charges/taxes/withholding are invented.
- **Quality behavior:** only posted receipts with pinned P3.3 adjusted quantity
  and deduction snapshot are aggregated; rejected/pending cannot be received;
  duplicate/missing/mismatched quality evidence is blocking; later ticket void
  or decision supersession becomes blocking `source_evidence_invalid` without
  rewriting receipt history.
- **Discrepancy workflow:** structured keys/types/severities with expected,
  actual, difference, unit, status `open`/`resolved`/`superseded`, resolution
  reason/evidence/actor/time and preservation. Blocking discrepancies prevent
  approval and settlement; warnings/info remain visible; resolution cannot alter
  source evidence or severity; duplicate resolution rejected; recalc supersedes
  prior open discrepancies.
- **Settlement preparation:** proposed-only `SP-YYYY-NNNNNN` records linked to
  approved calculation snapshot; statuses `prepared`/`cancelled`; reason required
  for cancellation; idempotent prepare/cancel; one active preparation per
  reconciliation/calculation and per commitment scope; no payment record or paid
  status; `payment_executed=false` in audit metadata. Supplier summaries group by
  currency with contract/PO/reconciliation/settlement drill-down and report
  actual payments as `not_implemented`.
- **Database changes:** migration 0044 creates seven tables, composite
  org/branch FKs, unique/check constraints, lookup/unique indexes, document
  sequence types, 10 frozen permission seeds, and immutability/lifecycle
  triggers. Migration 0045 splits live/approved scope uniqueness. Fresh/
  downgrade/upgrade/populated PostgreSQL verification is pending CI.
- **Transaction/concurrency evidence authored:** one handler = one transaction;
  lock order reconciliation -> receipts -> gate/ticket/inspection/decision -> PO
  -> contract allocation advisory -> contract; settlement scope advisory lock.
  Concurrency tests cover concurrent calculation, reversal/quality/amendment
  races, resolution, approval, settlement preparation, and duplicate
  idempotency. Rollback tests cover calculation/approval/resolution/settlement
  audit-failure boundaries. **Execution status: CI PostgreSQL verified.**
- **Authorization/isolation:** 10 new org-scoped capabilities (registry 135);
  every route/handler enforces permissions; tenant-scoped queries/foreign 404s;
  strict request schemas reject actor/tenant/status/amount smuggling; P1.2 has
  no separation-of-duties rule and none is invented. Tests authored for
  unauthorized/read-only/cross-tenant/spoofing paths. **Execution: pending CI.**
- **Verification:** local domain unit tests (19 new), full non-DB suite
  (603 passed), ruff/format/mypy, migration shape checks (0044/0045), and
  OpenAPI (15 P3.5 paths) passed. Authoritative CI run `51340488960` on
  `f23064a` passed Python 3.12 and 3.14 / PostgreSQL 17: 603 unit/architecture,
  564 integration/db, 108 concurrency, 5 legacy-upgrade, marker-union gate
  1270/1270 executed, 0 skipped/xfailed; format, lint, mypy, import-linter,
  bandit, dependency audit, least-privilege role probe, fresh/downgrade/upgrade/
  mid-revision/populated migrations, schema parity, and OpenAPI export passed.
- **Known limitations (deferred by scope):** no payment execution/payment
  voucher/bank integration/AP ledger/GL/journal/tax or withholding
  execution/supplier settlement/VAT/accounting; no additional invented commercial
  adjustments beyond pinned P3.3 quality deductions; no inventory valuation,
  production, sales, or Phase 4. Branch grant provisioning remains deferred
  (ADR-029 / D12 B3). Partial receipt of one physical load and cross-currency
  aggregation remain unsupported by design; supplier summary separates
  currencies.
- **Git evidence:** commits `f0509a5` (recon plan), `b553867` (domain rules),
  `8037d6f` (schema/permissions), `0c14c44`/`c58624e` (scope-index split/ORM
  alignment), `e0bf4de`/`75e55bf` (commands), `d1fb382`/`ddbff0f` (API/queries/
  facade), `084194c` (tests), `1f54a95` (docs), `8ccd5c9` (line flush fix),
  `0e5a8c7`/`9055886` (test fixture fixes), `de9f4f8` (stale-before-blocking
  approval ordering), `f23064a` (multi-line/supplier/discrepancy-auth test
  coverage). Unrelated pre-existing working-tree changes remain preserved and
  uncommitted. No Phase 4 work was started.

### P3.5 CI verification evidence (2026-12-23)

- **Final code/verification CI run:** `51340488960` on commit `f23064a` —
  **SUCCESS** on both Python 3.12 and 3.14 / PostgreSQL 17:
  - 603 unit/architecture
  - 564 integration/db
  - 108 concurrency
  - 5 legacy-upgrade (populated 0010 + data -> head)
  - marker-union gate **1270/1270** executed, 0 skipped/xfailed
  - format, lint, mypy, import-linter, bandit, dependency audit,
    least-privilege role probe, fresh migration upgrade/downgrade/upgrade,
    mid-revision upgrade, populated legacy upgrade, schema parity, and OpenAPI
    export all passed.
- Prior P3.5 green run `51337324422` on `9055886` passed 603 unit/architecture,
  563 integration/db, 108 concurrency, 5 legacy-upgrade, marker-union 1269/1269
  (before adding the final multi-line/supplier/discrepancy-auth coverage test
  `f23064a`).
- Intermediate P3.5 CI failures were investigated and resolved transparently:
  - Run `51317221079` on `1f54a95`: all new reconciliation calculations failed
    FK `fk_reconciliation_adjustment_line_org` because adjustment rows were
    inserted before line rows were flushed. Fixed by flushing line rows before
    dependent adjustment/discrepancy rows in `8ccd5c9`.
  - Run `51319222907` on `8ccd5c9`: three test-fixture defects (two contract
    amendment calls omitted required `changes={}`; multi-currency fixture loaded
    10,000 instead of net 10,000 kg for PKR). Fixed in `0e5a8c7`.
  - Run `51321306202` on `0e5a8c7`: approval returned unresolved-blocking before
    detecting stale source evidence when a contract price changed. Fixed by
    checking locked source fingerprint before blocking discrepancies in
    `de9f4f8`.
  - Run `51323099777` on `de9f4f8`: concurrency contract-amendment test omitted
    required `changes={}`. Fixed in `9055886`.
- P3.5 is **CI-GREEN** after verification/test remediation; independent owner
  review/acceptance remains pending (not self-claimed).

---

## P3.5 Verification Findings Resolution (2026-12-23)

Verification against `PROMPT.md` found the following gaps. Proposed fixes are
recorded before implementation; each finding is implemented, tested, committed,
and recorded separately.

| ID | Finding | Proposed fix | Status |
|---|---|---|---|
| P3.5-V1 | Blocking upstream-evidence discrepancies can be resolved as exceptions and approved without source correction/recalculation | Classified upstream-correction types; resolution returns `procurement.discrepancy_requires_upstream_correction`; migration 0046 DB trigger blocks bypass; over-receipt/exception/warnings still resolvable; regression/unit tests | FIXED `7a870cc` |
| P3.5-V2 | Audit metadata missing source/quality references, previous/resulting states, material quantity/money deltas, and per-discrepancy supersession audit | Calculation/approval/settlement/discrepancy audit payloads enriched with source/quality references, previous/resulting calculation summaries, quantity/monetary totals; each superseded discrepancy audited; tests | FIXED `9171438` |
| P3.5-V3 | Per-line reconciliation breakdown lacks required discrepancy summary | Added per-line discrepancy summary DTO/response (total/open/resolved/superseded/severity counts + IDs) in breakdown; regression assertions | FIXED `7da08da` |
| P3.5-V4 | DB missing cross-table currency/supplier/scope/amount/unit consistency guards; discrepancy numeric values untyped/unvalidated TEXT | Migration 0047 adds scope/calculation/line/receipt/adjustment/discrepancy/settlement triggers, unit snapshot guards, typed `value_kind` and canonical numeric check; tests | FIXED `6e14707` |
| P3.5-V5 | Contract-level reconciliation summary lacks contract-line quantity/discrepancy/drill-down summary | Added `GET /contracts/{id}/reconciliation-summary` with contract-line quantities, draft/approved/prepared amounts, discrepancies and reconciliation/settlement drill-down; tests | FIXED `d3cb723` |
| P3.5-V6 | Supplier summary drill-down indirect and permission-coupled | Summary items expose contract-line/PO-line/receipt/gate/ticket/inspection/decision/evaluation/spec/discrepancy refs; settlement-read users can open approved-reconciliation breakdown only; tests | FIXED `928a449` |
| P3.5-V7 | Test coverage gaps and unused `currency_mismatch` category | Added missing-source/calculation-inconsistency/receipt-line unit tests and post-approval contract-edit snapshot/settlement immutability integration test; removed unsupported category via migration 0048/ORM/domain | FIXED `be52a50` |
| P3.5-V8 | Tax future-integration requirement not explicitly documented | Recorded tax handling (snapshots, withholding classification/rates, filing/remittance) as future accounting/tax integration requirement; no tax inferred/subtracted; module/project docs updated | FIXED `9d56952` |


### P3.5 verification remediation CI evidence (2026-12-23)

- **Final remediation CI run:** `51382650400` on commit `82ddbe6` — **SUCCESS**
  on both Python 3.12 and 3.14 / PostgreSQL 17:
  - 608 unit/architecture
  - 565 integration/db
  - 108 concurrency
  - 5 legacy-upgrade (populated 0010 + data -> head)
  - marker-union gate **1276/1276** executed, 0 skipped/xfailed
  - format, lint, mypy, import-linter, bandit, dependency audit,
    least-privilege role probe, fresh/downgrade/upgrade/mid-revision/populated
    migrations, schema parity, and OpenAPI export all passed.
- Intermediate P3.5 remediation CI failures were investigated and fixed:
  - Run `51375452975` on `9d56952`: new adjustment DB guard saw receipt snapshot
    rows before they were flushed in the same transaction. Fixed by flushing
    receipt rows before dependent adjustment/discrepancy rows in `2f88f7c`.
  - Run `51378129198` on `2f88f7c`: one contract-summary test expected 1,000,000
    prepared for a full-contract preparation that was 2,000,000. Fixed in
    `82ddbe6`.
- All P3.5-V1..V8 findings are FIXED with separate commits and CI evidence on
  head `82ddbe6`; independent owner review/acceptance remains pending (not
  self-claimed).

---

## Phase 3 Final Audit, Remediation & Production Acceptance (2026-12-27)

### Baseline (recorded before application-code changes)

- **Repository/branch:** `https://github.com/lightibulb/PackYoRiceBag`, branch
  `main`; local HEAD `c1f2233ccc447ce3ebc5c92c0b7da2482b0def1e`; local branch
  is 0 ahead / 0 behind `origin/main`.
- **Audit date:** 2026-12-27.
- **Working tree:** contains pre-existing unrelated local changes preserved
  uncommitted (`.gate-logs/ci-evidence.json`, `.gate-logs/runs.json`,
  `.gitignore`, `backend/alembic/versions/0030_*`, `0031_*`, several
  `scripts/*`, untracked `AGENTS.md`, `PROJECT_GUIDE.md`, `PROMPT.md`). No
  application changes were made before this baseline.
- **Latest relevant CI:** GitHub Actions run `51386787221` on `c1f2233` —
  completed/success on Python 3.12 and 3.14 / PostgreSQL 17 (documentation
  head following P3.5 remediation). Prior authoritative code run
  `51382650400` on `82ddbe6` passed 608 unit/architecture, 565 integration/db,
  108 concurrency, 5 legacy-upgrade, marker-union 1276/1276, 0 skipped.
- **Phase 3 components included in audit scope:** P3.1 procurement contracts
  and purchase orders (migration 0036); P3.2 gate entry/weighbridge (0037);
  P3.3 quality inspection/deductions (0038-0040); P3.4 purchase receipts and
  minimal inventory receiving (0041-0043); P3.5 reconciliation/settlement
  preparation (0044-0048); D10 abandoned-import expiry (0035); deployment/
  operational artifacts and docs; complete migration chain 0001-0052; test
  suites and CI workflow.
- **Known unresolved items carried into audit (to verify, not assume):**
  D11 live HTTPS ingress verification/deployment; D10 approval/retention
  schedule and documentation consistency; backup/restore rehearsal and
  operational recovery evidence; ADR-013 host profile Proposed; independent
  owner acceptance pending; deferred branch-level grant provisioning
  (ADR-029/D12 B3); no payment/AP/GL/tax/Phase 4 implementation (out of scope).
- **Scope of review:** functional correctness, accounting-domain correctness,
  database/data integrity, transaction and concurrency behavior, migration
  safety, test quality, and production operations readiness for Phase 3.
  Excluded: exploit-oriented vulnerability hunting/penetration testing,
  offensive security research, actual payment/AP/GL/tax execution, and all
  Phase 4 implementation.

### Audit scope, method, and tooling

- **Scope:** P3.1–P3.5 procurement/inventory code and queries, reconciliation/
  settlement domain calculations and lifecycle, ORM/migrations 0001–0052,
  database triggers/constraints, transactions/locking/concurrency, realistic
  rice-mill procurement scenarios, test quality, deployment/ops artifacts,
  D10 abandoned-upload expiration, D11 Caddy/ingress, runtime least-privilege,
  and production-readiness gates. Excluded: offensive security testing,
  payment/AP/GL/tax execution, and all Phase 4 work.
- **Method:** independent source audit across three read-only review tracks
  (P3.5 lifecycle/accounting/queries, P3.1–P3.4 implementation/migrations,
  tests/operations/migrations), direct pure-domain reproduction, narrow tests
  before full no-DB suite, and CI for real PostgreSQL integration/concurrency/
  migration/mypy/OpenAPI gates. Local environment has no PostgreSQL; DB suites
  are CI-authoritative.
- **Local pre-change baseline:** `ruff check` clean; `ruff format --check`
  clean; `pytest tests/unit tests/architecture -q -m 'not db'` = 608 passed,
  0 skipped on `a57a346`/`c1f2233` tree.
- **Local post-change verification:** `ruff check` clean;
  `ruff format --check` clean; `pytest tests/unit tests/architecture -q -m
  'not db'` = 614 passed, 0 skipped (1 Starlette/httpx deprecation warning) on
  the fixed tree. `mypy` first CI run exposed two nullable type errors from the
  F-03 validation refactor; fixed in `2733bab`.

### Findings register

| ID | Severity | Status | Location / summary | Fix commit / regression |
|---|---|---|---|---|
| F-01 | High | FIXED | `reconciliation_rules.py:1062-1067` missing deduction components with non-zero snapshot deduction produced no blocking discrepancy | `ecc23e6`; `test_missing_deduction_components_with_nonzero_deduction_are_blocking` |
| F-02 | High | FIXED | `reconciliation_rules.py:624-626,1044-1059` duplicate deduction rule lines applied/persisted twice as adjustments | `8543b86`; updated `test_duplicate_deduction_snapshot_is_blocking_and_not_applied_twice` |
| F-03 | Medium | FIXED | `reconciliation_rules.py:527-623` malformed deduction snapshot fields caused raw DB errors instead of blocking discrepancies | `9a5f373` + mypy narrowing `2733bab`; `test_malformed_deduction_snapshot_fields_are_blocking_not_db_errors` |
| F-04 | Medium | FIXED | `reconciliation_rules.py:755-810` `receipt_line_mismatch` could not persist under 0047 receipt-evidence guard | `819d877`; `test_unmatched_receipt_line_is_blocking` asserts evidence snapshot |
| F-05 | Medium | FIXED | `reconciliation_repositories.py:534-535` settlement list `date_to` excluded entire end day | `33dfeb4`; `test_settlement_preparation_date_filters_include_entire_end_day` |
| F-06 | High | FIXED | `reconciliation_queries.py:431-432` settlement-only reader could request arbitrary non-approved calculation snapshot | `64cbf54`; assertions in `test_contract_amendment_stale_blocking_over_receipt_resolution_and_history` |
| F-07 | Medium | FIXED | `commands/reconciliations.py` create idempotency branch masked duplicate-scope race as idempotency conflict | `c8828c1` + `0dae490`; `test_concurrent_create_reconciliation_same_idempotency_key`, `test_concurrent_create_reconciliation_different_keys_duplicate_scope` |
| F-08 | High | FIXED | `commands/tickets.py:537-561` second reweigh erased prior reweigh supersession provenance/reason | `8b33356`; `test_reweigh_preserves_prior_reweigh_provenance` |
| F-09 | Medium | FIXED | `commands/gate_entries.py:311-312` registered gate entry with active ticket accepted identity/reference edits | `050a991`; `test_gate_entry_is_locked_once_ticket_exists` |
| F-10 | Medium | FIXED | `quality_rules.py:113-119`, `quality_inspections.py:997-1033` `submit-review` allowed `ready_for_evaluation` without evaluation | `9508ecc`; `test_document_and_inspection_transitions`, `test_submit_review_requires_evaluated_inspection` |
| F-11 | High | FIXED | `quality_inspections.py:1188-1218` conditional acceptance with only `override_reason` dropped justification and made decision receipt-ineligible | `8510c19`; `test_conditional_acceptance_preserves_override_reason_for_receiving` |
| F-12 | Medium | FIXED | `quality_inspections.py:1287-1362` reinspection idempotency digest omitted `specification_id` | `5e6f867`; `test_reinspect_idempotency_key_conflicts_on_specification_change` |
| F-13 | Medium | FIXED | `quality_models.py:751-755` ORM active-inspection index predicate drifted from migration 0040 | `9f7e469`; `test_quality_inspection_active_index_matches_migration_0040` |
| F-14 | Medium | FIXED | `weighbridge_rules.py:190-220`, `quality_rules.py:277,536`, `receipt_rules.py:88,124`, `inventory/domain/rules.py:38` canonical/mass validators exceeded `NUMERIC(18,12)` storage envelope | `bf6529e`; boundary tests in weighbridge/quality/receipt/inventory unit suites |
| F-15 | High | FIXED | `scripts/provision_ci_roles.py:28,242-279` `.env.example` template placeholder passwords accepted by role provisioning | `803e407`; `test_template_placeholder_passwords_and_database_url_are_rejected` |
| F-16 | Medium | FIXED | `docker-compose.yml:90-95` Compose app healthcheck used liveness `/healthz`, not DB readiness `/readyz` | `aa4191e`; `test_deployment_artifacts.py` assertion + deployment guide |
| F-17 | Medium | FIXED | `backend/alembic/env.py:16-41` omitted Phase 3/inventory model imports from metadata | `8e9d902`; `test_alembic_env_imports_every_module_model_file` |
| F-18 | Low | FIXED | `docs/guides/deployment.md:74-79` misstated bootstrap password source | `9b71f87`; architecture test assertion |
| F-19 | High | ACCEPTED | D12 status contradiction resolved in `STATUS.md`/`PHASE3-GATES.md`/`ADR-029` (`3659721`); owner direction recorded 2026-12-30 for a practical **single-branch deployment posture** with organization-scoped permissions and Operations console warning when multiple active branches exist (`0144e0c`, `f7d45bc`). ADR-029 remains Proposed; branch-scoped grants are required before multi-branch expansion. | Owner direction recorded; `test_d12_gate_status_is_consistent_across_documents`, Operations console `branch_authorization.warning` integration |
| F-20 | High | FIXED | P3.2 `weighment_event`/finalized `weighbridge_ticket` lacked DB immutability triggers | `1640ec2` migration 0049; runtime-role `test_runtime_role_cannot_mutate_weighment_history_or_finalized_ticket` (`c3298ef` aligns runtime SQLSTATE expectations) |
| F-21 | High | FIXED | Branch-scoped references lacked composite organization+branch FKs on gate_entry/inspection/receipt/inventory | `9651a57` migration 0051 + ORM parity; FK/guard assertions in `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert` |
| F-22 | Medium | FIXED | Quality evaluation lacked documented `FOR SHARE` locks on specification/policy rows | `7709da3`; `test_evaluation_takes_shared_locks_on_active_spec_and_policy` |
| F-23 | Medium | FIXED | Silent caps in summaries/breakdowns/audit counts/supersession and supplier N+1 queries | `71ef627` + mypy follow-up `40c4964`; `test_reconciliation_audit_summary_is_not_capped_at_10000_discrepancies` |
| F-24 | Medium | FIXED | DB guards allowed cross-reconciliation approved calculation and direct INSERT of resolved upstream discrepancy | `1f263af` migration 0050 + trigger replace `4b5f2ee`; `test_db_guards_block_cross_reconciliation_approval_and_resolved_insert` |
| F-25 | Medium | FIXED | Contract reconciliation summary ignored posted receipts awaiting reconciliation | `9256797`; `test_contract_summary_includes_posted_receipts_before_reconciliation` |
| F-26 | Medium | FIXED | Create idempotency lookup occurred after external validation; unnormalized digests in several handlers | `6e68764`; contract/PO/gate/quality integration tests including retry-after-validation cases |
| F-27 | Medium | FIXED | Migration 0047 `value_kind` had no backfill for numeric rows; 0048 had no pre-existing `currency_mismatch` handling | `3073af6` migration 0052 + `test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind`; `5d23db7` preflight/atomic-failure test `test_populated_0047_currency_mismatch_preflight_blocks_0048`; preflight runbook in `docs/guides/backup-recovery.md` (app path never emitted `currency_mismatch`) |
| F-28 | Medium | FIXED | Populated 0042 duplicate gate-receipt and populated downgrade failures | `0cbc9c0` preflight/recovery runbook; `5d23db7` `test_populated_0035_downgrade_to_0034_fails_atomically_with_expired_job`; historical migrations unchanged, production rollback is restore-from-backup |
| F-29 | Low/Medium | FIXED | Test-quality gaps: conditional D10 races, privileged trigger probes, substring D11 artifacts, registry/seed metadata, hardcoded head, sleep-based fiscal race | `265c3f3` (D10 assertions, fiscal lock-wait probe, registry equality, deployment env test); `3ebeab4` (runtime-role probes, Compose/Dockerfile/Caddy CI validation); `7d09746` (audit column fix); `3073af6`/`5d23db7` (derived/populated migration tests) |
| F-30 | Medium | BLOCKED | D10/D1 retention systemd timer/service templates and heartbeat/console support implemented (`0144e0c`, `f7d45bc`); production scheduler is not installed/executed yet | Operations owner must install/verify timer (or Render Cron Job) and produce fresh heartbeat; policy accepted |
| F-31 | High | BLOCKED | Automated backup timer/script and restore-drill heartbeat instructions added (`0144e0c`, `f7d45bc`) plus runbook (`0cbc9c0`); rehearsal evidence remains absent | Operations owner must perform/record scratch restore drill and record `restore_drill` heartbeat; `docs/guides/backup-recovery.md` says NOT YET REHEARSED |
| F-32 | Medium | BLOCKED | `pg_stat_statements` provisioning, Operations assurance page/status API, and heartbeat evidence are implemented (`0cbc9c0`, `0144e0c`, `f7d45bc`); external uptime/error/disk/backup alerts are not deployed or verified | Deployment owner must provision external alerting/uptime monitoring and verify production observability |
| F-33 | Blocking | VERIFIED | D11 live HTTPS ingress verification executed against deployed Render frontend `https://pyrb-web.onrender.com` on 2026-12-30 (live `c9c37ee`): `http_status=413 host=pyrb-web.onrender.com loopback=False`, `INGRESS_VERIFIED`, exit 0 (Render target `9d38f8a`/`f540ee1`, probe timer/heartbeat + console `0144e0c`/`f7d45bc`; evidence in 2026-12-30 section below) | Record an `ingress` heartbeat for `/operations` as an operator action and re-run the probe after ingress changes |
| F-34 | Medium | FIXED | Reporting-role raw payload/PII grants/default future-table privileges and runtime image dev lockfile packages | `cdfc667`; removed `mdm.import_row`/party contact/address report grants, revoked default table privileges, added runtime-only `backend/requirements.prod.lock`; tests in `test_provision_ci_roles.py`, `test_provisioned_role_privileges.py`, `test_deployment_artifacts.py`. Independent external security audit not performed. |
| F-35 | Low | FIXED | D10 wording/acceptance status drift; stale evidence script missing P3 procurement suites; STATUS CI snapshot predates audit | `3659721` docs reconciliation; `f632706` P3 suites in `scripts/verify_ci_evidence.py`; final STATUS/evidence updates in this documentation commit; pre-existing local `.gate-logs` working changes preserved uncommitted |
| F-36 | High | FIXED | Render deploy log (`pyrb-deploy-69590e9-2026-12-28-0018.log.txt`) showed the image ran the Dockerfile default `uvicorn` CMD instead of `render_entrypoint.py`; API failed with `DatabaseSettings.url` missing after `dockerCommand`/`preDeployCommand` were not applied | `f540ee1`; Dockerfile default `render_entrypoint.py default`, Render/Caddy image default selection, `DATABASE_URL` fallback, regression tests (`24 passed`); live Render redeploy still required |

### Suspected / unverified risks and accepted limitations

- F-34 repository security hardening is implemented in `cdfc667` (reporting
  role no longer reads raw payload/PII tables, default future-table grants
  removed, runtime-only image lock); an independent external security audit was
  not performed and production security confirmation remains an owner item.
- Stage/production environment cannot be exercised locally: D11 live ingress
  request-size enforcement, domain/TLS/ACME behavior, backup/restore, and
  external monitoring remain unverified/blocked.
- Historical migration downgrades are not a production recovery strategy;
  populated data/permissions prevent population downgrades in several cases and
  migration tests prove failure is atomic. Recovery requires the documented
  backup/restore procedure; rehearsal evidence remains blocked (F-31).
- Phase 3 boundaries remain accepted: no payment execution, AP/GL, tax, or
  inventory valuation; settlement preparation is only a proposed obligation;
  single uvicorn worker and in-process login rate limiter require an ADR before
  replicas.
- D10 policy is owner-approved in `PHASE2-DECISIONS.md` (2026-12-16), not an
  unapproved guess; implementation is verified but automatic scheduling remains
  an operations/infrastructure gate (F-30).
- D12 documentation is now consistent (ADR-029 Proposed; gate OPEN); the owner
  recorded a practical single-branch posture on 2026-12-30 with Operations
  console warning for multiple active branches; branch-scoped grants must be
  implemented before multi-branch expansion (F-19 ACCEPTED under restriction).

### Remediation fixes and regression tests (separate commits)

- `ecc23e6` — block missing deduction evidence in reconciliations.
- `8543b86` — apply duplicate deduction evidence once.
- `9a5f373` — validate deduction snapshot fields before persistence;
  `2733bab` — mypy narrowing follow-up for validated quantities.
- `819d877` — persist unmatched receipt evidence with line discrepancy.
- `33dfeb4` — include end day in settlement date filter.
- `8b33356` — preserve prior reweigh provenance.
- `050a991` — lock gate entry edits while ticket is active.
- `9508ecc` — require evaluation before quality review submission.
- `8510c19` — preserve conditional acceptance justification.
- `5e6f867` — include specification in reinspection idempotency digest.
- `9f7e469` — align quality inspection index metadata with migration.
- `64cbf54` — restrict settlement-only breakdown to approved calculation.
- `c8828c1` — map duplicate-scope create race to duplicate error;
  `0dae490` — recheck idempotency before duplicate-scope rejection (same-key race).
- `803e407` — reject template placeholder secrets during provisioning.
- `aa4191e` — use database readiness check for app health.
- `8e9d902` — import all Phase 3 models for Alembic metadata.
- `9b71f87` — correct deployment bootstrap password source.
- `bf6529e` — bound canonical mass to numeric storage envelope.
- `7709da3` — take shared locks on active quality specification/policies during evaluation.
- `9256797` — include posted contract deliveries in contract summary.
- `71ef627` + `40c4964` — remove silent reconciliation caps and batch supplier lookups.
- `6e68764` — validate after idempotency lookup and normalize idempotency payloads.
- `1640ec2` — add P3.2 weighbridge event/finalized-ticket immutability triggers (0049).
- `1f263af` + `4b5f2ee` — close P3.5 cross-reconciliation approval and discrepancy-insert guards (0050).
- `9651a57` — add branch composite FKs/line guards (0051).
- `3073af6` — backfill discrepancy `value_kind` (0052).
- `265c3f3` — harden retention races, fiscal lock-wait probe, permission registry equality, runtime-role probes.
- `c3298ef` — align weighbridge runtime SQLSTATE probes and remove invalid finalized-ticket setup mutation.
- `0cbc9c0` — add backup/recovery runbook, pre-migration backup step, retention cron, and `pg_stat_statements` Compose provisioning.
- `3659721` — reconcile D12/D10 documentation and gate status.
- `3ebeab4` — add runtime-role guard probes and CI Compose/Dockerfile/Caddy validation.
- `5d23db7` — add populated migration preflight/atomic-downgrade tests.
- `f632706` — require Phase 3 procurement suites in CI evidence verifier.
- `7d09746` — fix audit event org column in purge race assertion.
- `cdfc667` — security hardening: remove reporting-role raw payload/PII grants and implicit default table grants; runtime image uses `backend/requirements.prod.lock`.
- `0144e0c` — add operations assurance status API, service-actor heartbeat CLI/audit catalogue, systemd timer/script templates, Render heartbeat command, and practical Phase 3 decision docs.
- `f7d45bc` — add Operations assurance console UI (`/operations`) with heartbeat freshness, branch posture warning, and manual retention action.
- `f20dd88` — avoid privileged `shared_preload_libraries` inspection by runtime role in operations status.

### Verification commands and outcomes

- Local (Termux/Python 3.14, no PostgreSQL):
  - `ruff check backend/src backend/tests` — exit 0.
  - `ruff format --check backend/src backend/tests` — exit 0 (435 files).
  - `pytest tests/unit tests/architecture -q -m 'not db'` — **617 passed**,
    0 skipped, 1 Starlette/httpx deprecation warning (pre-2026-12-30 baseline;
    final CI unit/architecture count is 638 on the audited code commit).
  - Narrow unit/architecture suites for touched areas passed; final CI frontend
    job also passed TypeScript check and production Vite build.
- CI (GitHub Actions matrix Python 3.12 & 3.14 / PostgreSQL 17):
  - **Final audited code run `52686406564` on `f20dd88` — SUCCESS** on both
    matrix jobs and the frontend job. Exact suite counts per Python version:
    **638 unit/architecture**, **584 integration/db**, **111 concurrency**,
    **8 legacy-upgrade**, marker-union **1328/1328 executed, 0 skipped/xfailed**.
    Format, lint, mypy, import-linter, bandit, pip-audit, least-privilege role
    probe, fresh/mid-revision/populated migrations, schema parity, OpenAPI
    export, `docker compose --env-file .env.example config --quiet`, Dockerfile
    build (`pyrb:ci`), and `caddy validate` all passed; frontend typecheck and
    Vite production build passed. Evidence verifier exited 0 (FULL), parsed 1328 JUnit
    testcases, and confirmed all 27 required P2/P3 suites present.
  - Intermediate remediation runs were investigated and resolved transparently:
    `52120645074`/`52122140656` (0049/0050 migration/trigger/mypy fixes),
    `52123341769` (0049 runtime test expectations), `52124811657` (audit event
    column typo in retention race test). CI-only failures were fixed without
    weakening assertions; all final required suites passed.
- DB/migration/concurrency/least-privilege suites are CI-authoritative; D11
  live HTTPS, restore rehearsal, external monitoring, and scheduler installation
  remain blocked operational gates.

### Additional Render deployment target (2026-12-27)

- **Commit:** `9d38f8a23e2a18d61bc63e1f9e0748ff5efb386a` — additive Render
  Blueprint target; `docker-compose.yml` and the Compose workflow remain
  supported and unchanged. Preceded by operator-console commit `1b70d31` and
  Compose/Caddy SPA integration commit `a547b2c`.
- **Artifacts:**
  - `render.yaml` — public `pyrb-web` Caddy web service, private `pyrb-api`
    (`pserv`, single uvicorn worker, pre-deploy migrate/provision), private
    `pyrb-worker`, and private PostgreSQL 17 `pyrb-postgres` (`ipAllowList: []`,
    `pyrb_owner`), paid plans in `oregon`; `pyrb-secrets` env group uses
    `generateValue: true` for `PYRB_APP_PASSWORD`/`PYRB_REPORT_PASSWORD`;
    production guards enforced for API/worker; `/healthz` web health check.
  - `deploy/render/Caddyfile` — `auto_https off`, `:{$PORT:10000}`, 1 MiB body
    limit, SPA fallback, `/api/*` + `/healthz` + `/readyz` proxy, security
    headers, JSON stdout logs, and trusted client-IP mapping/forwarding-header
    rewrite/strip for Render's `CF-Connecting-IP` edge.
  - `scripts/render_entrypoint.py` — `migrate`, `serve`, `worker`, `bootstrap`
    commands; normalizes `postgresql://` to `postgresql+psycopg://`, builds
    URL-encoded least-privilege `pyrb_app` URLs, scrubs owner/app/report/
    bootstrap secrets before runtime exec, validates `PORT`, and runs single
    worker uvicorn with proxy headers; `Dockerfile` copies it and gives the
    non-root user Render Shell/SSH compatibility; `deploy/Dockerfile.caddy`
    copies the Render Caddyfile; CI validates the Render Caddyfile.
  - Docs updated: `docs/guides/deployment.md` (Render topology, prerequisites,
    pre-deploy, role/`pg_stat_statements` verification gates, bootstrap
    security, trusted proxy/client-IP contract, D11 probe),
    `docs/guides/backup-recovery.md`, `docs/project/STATUS.md`,
    `docs/project/OPEN-ISSUES.md`.
- **Tests/verification:** `pytest backend/tests/unit/platform/test_render_entrypoint.py
  backend/tests/architecture/test_deployment_artifacts.py -q` → **21 passed**
  (entrypoint URL normalization/encoding, env scrubbing across commands,
  uvicorn args, port validation, migrate ordering/failure, bootstrap dispatch;
  Render Blueprint/Caddy/CI/guide architecture assertions); earlier full
  architecture suite 47 passed; `ruff check` and `ruff format --check` clean on
  touched Python files; YAML/AST parse and `git diff --check` clean.
  `render.yaml` structurally validated against Render's Blueprint schema.
  Local environment has no `caddy`, `docker`, or PostgreSQL; Render Caddyfile
  validation runs in CI via `caddy validate`.
- **Unchanged blockers (2026-12-27 snapshot):** at that snapshot D11 was
  **OPEN** (F-33 **BLOCKED**), no Render deployment existed, and the live probe
  `python scripts/verify_ingress_limit.py --base-url https://<render-domain>`
  had not been run. Subsequent 2026-12-28/30 deployments, the provisioning
  remediation, and the passing 2026-12-30 ingress probe are recorded below.
  Render default-user `CREATEROLE`, `pg_stat_statements` preload/extension,
  backup restore rehearsal (F-31), external monitoring (F-32), scheduler
  installation (F-30), and live private-network/client-IP behavior remained
  unverified operator gates at that snapshot. Production remains **NOT READY**
  for the remaining gates; Phase 4 must wait.

### Render deployment failure follow-up (2026-12-28)

- **Observed failure:** The deploy log for commit `69590e9` (user-supplied
  `pyrb-deploy-69590e9-2026-12-28-0018.log.txt`) built the root `Dockerfile`
  successfully but started its default `uvicorn` command directly (`127.0.0.1:8000`),
  then exited with `pydantic ... DatabaseSettings ... url Field required`.
  `render_entrypoint.py` and the pre-deploy migrate/provisioning command were
  not invoked, and the service had no `PYRB_DATABASE__URL` (the expected
  entrypoint-derived value).
- **Fix commit:** `f540ee1ed957968b8d9448519afa55003bbcd99f` —
  - `Dockerfile` default `CMD` now runs
    `python /app/scripts/render_entrypoint.py default`.
  - `render_entrypoint.py default` selects `serve` for Render `web`/`pserv`
    services, `worker` for Render `worker` services (documented `RENDER` /
    `RENDER_SERVICE_TYPE`), and keeps the loopback-only `127.0.0.1:8000`
    single-worker local default off Render.
  - Entry-point owner URL resolution accepts `PYRB_RENDER_OWNER_URL` or
    Render's standard `DATABASE_URL` alias and scrubs both owner connection
    secrets, role passwords, bootstrap password, and `DATABASE_URL` before
    runtime `exec`.
  - `deploy/caddy-entrypoint.sh` is the Caddy image default command: it picks
    `/etc/caddy/render.Caddyfile` when `RENDER=true` or `PYRB_API_UPSTREAM` is
    present, otherwise `/etc/caddy/Caddyfile` for Compose.
  - Deployment guide and architecture/unit tests updated.
- **Verification:** `pytest backend/tests/unit/platform/test_render_entrypoint.py
  backend/tests/architecture/test_deployment_artifacts.py -q` → **24 passed**;
  `ruff check` and `ruff format --check` clean; `sh -n
  deploy/caddy-entrypoint.sh`, YAML/AST parse, and `git diff --check` clean.
  At that 2026-12-28 point, live Render redeploy and public HTTPS
  `/healthz`/D11 verification remained operator actions; the later 2026-12-30
  deployment and verification are recorded below.

### Practical closeout implementation (2026-12-30)

Following owner direction to proceed with the practical recommendations and
surface them in the operator console:

- **Owner decision record:** `docs/project/PHASE2-DECISIONS.md`,
  `PHASE3-GATES.md`, `STATUS.md`, and `ADR-029` now record the single-branch
  posture (organization-scoped procurement/inventory permissions; branch grants
  required before multi-branch expansion). D12 remains OPEN in the architecture
  gate; F-19 is accepted under the recorded restriction.
- **Security hardening (`cdfc667`):** reporting role loses access to raw
  `mdm.import_row` payload and party contact/address PII tables; broad default
  future-table privileges are revoked; runtime image installs the runtime-only
  `backend/requirements.prod.lock` (dev/test tools excluded). Tests cover unit
  grants, least-privilege DB probes, and Dockerfile/lock assertions.
- **Operations backend (`0144e0c`, `f20dd88`):** new `GET /api/v1/operations/status`
  (gated by `audit:events.read`) reads append-only service heartbeats and live
  DB extension/readiness checks; `scripts/record_ops_heartbeat.py` records
  service-actor heartbeats; `scripts/render_entrypoint.py heartbeat` builds the
  least-privilege Render DB environment; `deploy/systemd/` provides retention,
  encrypted backup, and D11 ingress probe timers/services that record heartbeats.
- **Operator console (`f7d45bc`):** `/operations` shows retention, backup,
  restore-drill, and ingress freshness; `pg_stat_statements` status; active
  branch posture warning; and a permission-gated manual retention action. It
  never fabricates evidence for missing heartbeats.
- **Remaining operational evidence:** at practical closeout time timer
  installation, one live D11 probe, one restore drill, external alerting, and
  scheduler execution remained operator actions; the live D11 probe was
  subsequently executed and verified on 2026-12-30 (see the Render remediation
  section below), while backup/restore, external alerting, and scheduler
  execution remain BLOCKED. Recording the production ingress heartbeat in
  `/operations` remains an operator action.

### D10 and D11 status

- **D10:** Owner-approved 90-day policy recorded in
  `docs/project/PHASE2-DECISIONS.md` (2026-12-16); migration 0035, retention
  operation, audit/payload clearing, and tests verified. `deploy/systemd/pyrb-retention.*`
  and the Operations console heartbeat/manual action are implemented
  (`0144e0c`, `f7d45bc`), but no production timer/scheduler has been installed
  or verified by the operations owner — **BLOCKED** (F-30). **ACCEPTED policy /
  VERIFIED implementation / repository automation ready / BLOCKED deployed
  scheduling**.
- **D11:** Artifacts complete (Compose and additional Render target `9d38f8a`);
  static middleware/Compose/Caddy checks and CI validation pass; scheduled
  ingress probe/heartbeat and `/operations` evidence surface are implemented
  (`0144e0c`, `f7d45bc`). Live verification against the deployed Render frontend
  `https://pyrb-web.onrender.com` on 2026-12-30 exited 0 with
  `http_status=413 host=pyrb-web.onrender.com loopback=False` and
  `INGRESS_VERIFIED` (no application problem code; API private service;
  `pyrb-postgres ipAllowList: []`) — **VERIFIED** (F-33). Recording the
  production ingress heartbeat for `/operations` remains an operator action;
  re-run the probe after any ingress configuration change.

### Outstanding decisions and final summary

- **Final audited code commit:** `f20dd88def3c914cc20becef567e3252811be5d2`.
- **Final documentation/evidence head:** the documentation commit following
  `f20dd88`; its CI run is recorded in the final handoff and must be green on
  the exact repository HEAD. Canonical evidence is this register; pre-existing
  local `.gate-logs` working changes are preserved uncommitted.
- **Final CI run on audited code:** `52686406564` on `f20dd88` — **SUCCESS** on
  Python 3.12/3.14 + PostgreSQL 17 and the frontend job; **638 unit/architecture**,
  **584 integration/db**, **111 concurrency**, **8 legacy-upgrade**,
  marker-union **1328/1328 executed, 0 skipped/xfailed**; Compose/Dockerfile/
  Caddy validation, frontend typecheck/build, and evidence checks passed.
- **Deliverables:** `docs/phase-3/PHASE_3_AUDIT_REPORT.md` and
  `docs/phase-3/PHASE_3_ACCEPTANCE_CHECKLIST.md` (plus this register and
  `docs/project/STATUS.md`).
- **Findings:** 36 registered as of 2026-12-30: **31 FIXED**, **1 VERIFIED**
  (F-33 D11 live ingress probe), **1 ACCEPTED** (F-19 single-branch deferral with
  restrictions), **3 BLOCKED** operational gates (F-30, F-31, F-32), **0**
  accepted as product-policy defects.
- **Production acceptance decision:** **NOT READY** (restore-drill rehearsal,
  deployed retention scheduler, and external monitoring/alerting evidence
  remain blocked; D11 live ingress verification passed on 2026-12-30 and Render
  services were confirmed live on `c9c37ee` in the remediation section below).
- **Phase 4:** **PHASE 4 MUST WAIT.** No Phase 4 implementation was started.

## Render API Deployment Provisioning Remediation (2026-12-30)

### Original failure

- Render API (`pyrb-api`, `srv-dcp4pskipgvc739j553g`) was live on old commit
  `ba3ac1b`; later commits `0230e37`, `9623af8`, `cdfc667`, `f20dd88`, and
  `8b2e2fe` all failed during pre-deploy with:
  `provisioning failed (sqlstate 42501); credentials are not shown`,
  then `Pre-deploy has failed` / `Exited with status 1`. The build and Alembic
  startup succeeded; the API never started on those revisions.
- Frontend (`pyrb-web`, `srv-dcp4qjkipgvc739j7etg`) and worker (`pyrb-worker`,
  `srv-dcp4pskipgvc739j554g`) were live on `8b2e2fe`, creating a
  frontend/API version mismatch.
- The exact migration/provisioning logs showed Alembic context/transactional
  DDL at `05:48:15Z`, then `provisioning failed (sqlstate 42501)` at
  `05:48:16Z`; no SQL statement was included in the application error.

### Confirmed root cause (evidence)

- Render PostgreSQL (`dpg-dcp4pfkipgvc739j40og-a`, PostgreSQL 17) server logs for
  the failed `8b2e2fe` pre-deploy at `2026-12-30T05:48:16.150Z` show, as the
  non-superuser `pyrb_owner` provisioning identity:

  ```text
  ERROR:  permission denied to alter role
  DETAIL:  Only roles with the SUPERUSER attribute may change the SUPERUSER attribute.
  CONTEXT:  SQL statement "ALTER ROLE pyrb_app LOGIN PASSWORD '<redacted>' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT"
  ```

- So the failing operation was the **existing-role update** branch of
  `scripts/provision_ci_roles.py` (inside its PL/pgSQL `DO` block), specifically
  `ALTER ROLE pyrb_app ... NOSUPERUSER ...` executed by `pyrb_owner`, not role
  creation, grants/revokes, ownership transfer, or an Alembic migration.
  SQLSTATE `42501` is PostgreSQL's insufficient-privilege error.
- Why it first worked: the successful `ba3ac1b` pre-deploy on 2026-12-28
  (`11:51:13Z`–`11:51:24Z`) ran `CREATE ROLE`, which is permitted for a
  `CREATEROLE` identity and does not attempt to change superuser-only attributes;
  its log contains `provisioned least-privilege roles: pyrb_app, pyrb_report`.
  Every subsequent pre-deploy found the roles already present and took the
  `ALTER ROLE ... NOSUPERUSER/NOBYPASSRLS ...` branch. PostgreSQL 17 requires
  SUPERUSER to change the SUPERUSER (and BYPASSRLS) attribute; Render-managed
  PostgreSQL does not grant SUPERUSER. This was a rerun/idempotency and
  privilege-model defect, not a missing `CREATEROLE` privilege (roles were
  created on the first deployment, and PostgreSQL 17 automatically grants the
  creating `CREATEROLE` role ADMIN OPTION on roles it creates).
- The old PL/pgSQL path also passed plaintext role passwords through dynamic SQL,
  which PostgreSQL logged in the failed `CONTEXT` statement (redacted above);
  that was an additional credential-exposure risk in failure logs.

### Remediation implemented

- **Commit `401adf8` — `fix(provisioning): make role reruns safe on managed PostgreSQL`:**
  - Existing roles are preflighted before any change: forbidden attributes
    (`SUPERUSER`, `CREATEDB`, `CREATEROLE`, `BYPASSRLS`, `INHERIT`) are rejected,
    the provisioning identity must have SUPERUSER or ADMIN OPTION on existing
    roles (safe failure otherwise), and roles must not own managed schemas/tables.
  - Existing roles now receive only `ALTER ROLE <role> LOGIN PASSWORD <verifier>`;
    `CREATE ROLE` is still used for missing roles with explicit least-privilege
    attributes. This works with the managed-Postgres `CREATEROLE` + ADMIN OPTION
    model without granting SUPERUSER or broader role-management privileges.
  - Passwords are converted client-side to PostgreSQL SCRAM-SHA-256 verifiers
    before DDL, so plaintext passwords no longer reach SQL statements or
    PostgreSQL failure logs. Role separation, runtime table grants,
    column-scoped reporting grants, PII/raw-payload exclusions, and future-table
    default-privilege revokes are preserved; future default revokes now cover
    both `pyrb_app` and `pyrb_report`.
  - Failures report `phase=<phase> operation=<category> sqlstate=<state>
    detail=<redacted message>` with URLs/passwords/verifiers redacted and never
    print SQL statements, parameters, or credentials. Provisioning still runs
    atomically in the caller's transaction (partial failure rolls back roles and
    grants).
  - Tests added: unit safe-statement/SCRAM/diagnostic tests; real-PostgreSQL
    integration tests for fresh + repeated provisioning as a non-superuser
    `CREATEROLE` owner, forbidden existing attributes, missing ADMIN OPTION,
    insufficient privilege (`42501` + redaction), existing role owning a managed
    table, and partial failure rollback/phase reporting; CI runs provisioning
    twice on a fresh database.
- **Commit `c9c37ee` — `test(api): verify Operations status contract and authorization`:**
  - Static architecture test compares the frontend `OperationsStatus`/
    `OperationsCheck` interfaces (and nested branch posture fields) with the
    backend Pydantic response models, verifies `/api/v1/operations/status` route
    registration and `audit:events.read` guard, and checks the frontend API base
    `/api/v1` plus Operations navigation permission.
  - Real-PostgreSQL API test verifies unauthenticated (401) and
    unauthorized-permission (403) denial, foreign-organization denial, and an
    authorized response matching the exact frontend contract fields.
- **Security review:** no runtime identity gains SUPERUSER/CREATEROLE, no
  elevated runtime URL is used, reporting role remains read-only with PII/raw
  import payload restrictions, future-table defaults remain revoked, and
  existing roles with unexpected elevated attributes or object ownership fail
  closed. Residual risk: the script requires a database identity with
  `CREATEROLE`/ADMIN OPTION for role lifecycle (the Render owner identity that
  created the roles satisfies this); roles created by another identity without
  ADMIN OPTION must be handled by an authorized owner. Browser-level
  authenticated Operations UI smoke has not been performed.

### Tests and CI evidence

- Local targeted verification (Termux, no PostgreSQL/argon2): focused unit and
  architecture tests passed — `pytest tests/unit/iam/test_provision_ci_roles.py
  tests/unit/platform/test_render_entrypoint.py
  tests/architecture/test_operations_contract.py
  tests/architecture/test_docs_consistency.py
  tests/architecture/test_deployment_artifacts.py -q` → **52 passed**;
  `ruff check`/`ruff format --check` and `git diff --check` clean on touched
  Python files; local environment cannot run PostgreSQL integration tests.
- **CI run `52703706017` on commit `c9c37ee` — SUCCESS** on both Python 3.12.16
  and 3.14.11 with PostgreSQL 17 and the frontend job:
  - Provisioning step executed twice (fresh + repeated), both logging
    `provisioned least-privilege roles: pyrb_app, pyrb_report`.
  - Unit/architecture: **647 passed**; integration/db: **592 passed**;
    concurrency: **111 passed**; populated legacy upgrade: **8 passed**;
    marker-union gate **1345/1345 executed, 0 skipped/xfailed**.
  - Frontend TypeScript check and production Vite build passed; format, lint,
    mypy, import-linter, bandit, dependency audit, least-privilege runtime proof,
    fresh/mid-revision/populated migrations, schema parity, OpenAPI export, and
    Compose/Dockerfile/Caddy validation passed.

### Render deployment and post-deploy verification (actual state)

- Push/CI success caused the existing `autoDeployTrigger: checksPass` Blueprint
  behavior to deploy `pyrb-api` automatically. No manual Render service,
  database ownership/role-grant, environment/secret, or network allowlist
  changes were made; the repository pre-deploy command itself re-applied the
  intended least-privilege grants and refreshed SCRAM password verifiers for
  the unchanged Render env-group passwords. Render confirmed:
  - `pyrb-api` deployment `dep-dcqbbuuk1f9s738j6thg` on `c9c37ee`:
    `status=live`, created `2026-12-30T07:42:51Z`, finished
    `2026-12-30T07:43:35Z`; previous `ba3ac1b` deployment is `deactivated`.
    Pre-deploy logs at `07:43:19Z`–`07:43:23Z` show Alembic context/transactional
    DDL, `provisioned least-privilege roles: pyrb_app, pyrb_report`, and
    `Pre-deploy complete!`; uvicorn startup completed at `07:43:34Z`.
  - `pyrb-web` deployment `dep-dcqbbuuk1f9s738j6t90` on `c9c37ee` is `live`
    (finished `07:43:06Z`).
  - `pyrb-worker` deployment `dep-dcqbbuuk1f9s738j6tbg` on `c9c37ee` is `live`
    (finished `07:43:17Z`).
- Public health through Render Caddy:
  `GET https://pyrb-web.onrender.com/healthz` → `200 {"status":"ok"}`;
  `GET https://pyrb-web.onrender.com/readyz` → `200
  {"status":"ready","checks":{"database":"ok"}}`.
- Operations route boundary through the live frontend proxy:
  `GET https://pyrb-web.onrender.com/api/v1/operations/status?org_id=<uuid>`
  without authentication returns `401` (`iam.session_expired`) from the new
  instance, confirming the route is registered and its auth guard is enforced;
  no authorized production session was available/used, so authorized response
  retrieval and browser-level `/operations` UI smoke remain unverified live
  checks (covered by CI integration/contract tests, not claimed as live).
- **D11 live ingress verification passed** (command run against deployed
  frontend on `c9c37ee`):
  `python scripts/verify_ingress_limit.py --base-url https://pyrb-web.onrender.com`
  exited `0` with:

  ```text
  http_status=413 host=pyrb-web.onrender.com loopback=False
  INGRESS_VERIFIED: the deployed ingress rejected the oversized body.
  Record this output, the deployed configuration and the URL to close D11.
  ```

  Render `pyrb-api` is a private service (`private_service`, no public URL) and
  `pyrb-postgres` has `ipAllowList: []`; no public port-8000 exposure exists.
  Recording the ingress heartbeat in `/operations` via the app CLI remains an
  operator action because no production application credentials were used; the
  probe output above is the D11 verification evidence.
- **Controlled redeploy procedure (documented; auto-deploy already executed):**
  deploy only a CI-green commit (`c9c37ee` verified by run `52703706017`);
  confirm Render owner role has `CREATEROLE`/ADMIN OPTION and a recent backup;
  let API pre-deploy run Alembic then provisioning; do not point runtime at
  owner, grant SUPERUSER, or change `ipAllowList`; if pre-deploy fails, keep the
  prior API deployment live, capture safe `phase/operation/sqlstate/detail`
  diagnostics, and restore from backup rather than downgrading; post-deploy run
  the health/ready checks, unauthenticated 401 check, authorized `/operations`
  check in a browser, and the D11 probe command above; rollback service code via
  Render deploy rollback and database via restore-from-backup.

### Remaining limitations and blockers

- **F-30 (BLOCKED):** daily D10/D1 retention scheduler/Cron not installed and
  verified in production; no fresh production retention heartbeat.
- **F-31 (BLOCKED):** restore drill not rehearsed; RPO/RTO not evidenced.
- **F-32 (BLOCKED):** external uptime/error/backup alerting not provisioned and
  verified.
- **F-19 (ACCEPTED):** restricted single-branch posture remains; multi-branch
  branch-scoped grants deferred.
- **Live UI smoke:** authenticated browser smoke of `/operations` remains
  outstanding; automated contract/auth tests and frontend CI build passed, and
  live unauthenticated route denial was confirmed. `/operations` will
  honestly show ingress/retention/backup heartbeats as `never` until an
  operator records production heartbeats.
- **Verdict:** Render API deployment blocker is **resolved and live-verified**
  on `c9c37ee`; Phase 3 is still **NOT READY** for production acceptance due to
  the remaining operational blockers above. Phase 4 has not started.

## Procurement Quality UI Findings Resolution (2026-12-31)

Thirteen static-review findings in `frontend/src/pages/procurement/Quality.tsx`,
`frontend/src/lib/constants.ts`, `frontend/src/lib/hooks.ts`,
`frontend/src/pages/Dashboard.tsx`, and the quality list/ticket APIs were
addressed one finding at a time. Unrelated pre-existing working-tree changes
remain uncommitted and were not included in any commit.

| # | Finding | Fix | Commit | Status |
|---|---|---|---|---|
| Q-UI-1 | Finalize dialog ignored `mandatory_rejection`, override permission, and backend reason rules | `FinalizeSheet` now receives `mandatoryRejection`/`canOverride`; mirrors backend `need_override`/`approval_required`; blocks unauthorized overrides; requires review/rejection reason and override/decision reason; binds `reason`/`override_reason` correctly | `a788d09` | FIXED |
| Q-UI-2 | Operational view keys/labels used backend-invalid `accepted` and `requiring_reinspection`, and raw underscores | Constants now use `finalized_accepted` and `requires_reinspection`; view chips render `OPERATIONAL_VIEW_LABELS` | `0009218` | FIXED |
| Q-UI-3 | Clicking “Designate this sample” did not preselect that sample | Designate dialog accepts `initialSampleId`; sample-row action passes the clicked sample id | `f9728ed` | FIXED |
| Q-UI-4 | Duplicate evaluation actions were shown for statuses the backend rejects | Removed duplicate/unconditional evaluate actions; single “Run evaluation” shows only for `ready_for_evaluation` with evaluate permission | `7181314` | FIXED |
| Q-UI-5 | Top “Record observation” was disabled until an active observation already existed | Disabled state now depends only on at least one collected sample | `f9e84e9` | FIXED |
| Q-UI-6 | “Submit for review” used finalize permission and could show for non-evaluated states | Action now requires `procurement:quality_inspections.evaluate` and status `evaluated` | `51f69a1` | FIXED |
| Q-UI-7 | Specification-selection copy implied evaluation-time selection although specifications are resolved at creation | Creation dialog and evaluation note now state that the specification is resolved/snapshotted at creation | `1819b2c` | FIXED |
| Q-UI-8 | Reinspect/Void actions were hidden for backend-allowed states | Reinspect shows for `evaluated`, `pending_review`, `finalized`; Void shows for all statuses except `superseded`/`voided` (including finalized), still permission-gated | `b169be7` | FIXED |
| Q-UI-9 | Inspection vs operations queue permissions were conflated in Quality and Dashboard | Separate `quality_inspections.read` and `quality_operations.read` gates; operational views call `/quality-operations/inspections` only with operations read; inspection-only users use `/quality-inspections`; dashboard queues use operations read | `1ed4a83` | FIXED |
| Q-UI-10 | Detail sheet silently truncated samples/observations at the default 50 | Detail loader requests up to 200 per page and paginates `/samples` and `/observations` until all rows are loaded | `a977dd9` | FIXED |
| Q-UI-11 | Parameter selectors included inactive parameters and inspection specification choices ignored eligibility scope | Active-only parameter lookup (`is_active=true`); inspection specification picker filters active date/branch/product/contract eligibility and resets explicit choice when ticket/product changes | `5a5a123`, `05b9855` | FIXED |
| Q-UI-12 | Branch-filtered specification/policy lists excluded organization-wide (`branch_id IS NULL`) documents | Backend repository branch filters include `branch_id IS NULL`; lookup queries pass branch scope; UI shows Organization-wide vs branch scope; regression test added | `3ff0937` | FIXED |
| Q-UI-13 | Inspection picker listed finalized tickets that already have an active inspection | Added `exclude_active_inspection=true` ticket-list filter using the active-inspection predicate; create-inspection picker uses it; regression test covers excluded until voided; README updated | `c86119d` | FIXED |

### Verification

- `python -m pytest tests/unit/procurement tests/architecture/test_route_authorization.py tests/architecture/test_operations_contract.py -q` → **87 passed**.
- `python -m pytest tests/architecture -q` → **52 passed**.
- `python -m mypy src/pyrb/modules/procurement/infrastructure/repositories.py src/pyrb/modules/procurement/infrastructure/quality_repositories.py src/pyrb/modules/procurement/application/queries.py src/pyrb/modules/procurement/api/routes.py` → **Success: no issues found in 4 source files**.
- `python -m py_compile` on all changed Python files and `git diff --check` → clean.
- Follow-up test commits `97db191` (ruff formatting), `7642082` and `821089c`
  (supply required fixture fields for scoped moisture policies/specifications)
  made the new PostgreSQL integration regression tests valid and CI-green.
- **GitHub Actions CI run `52909873017` on pushed commit `821089c` passed
  completely**: frontend lockfile install, TypeScript type check, and
  production build; backend format, lint, mypy, import-linter, bandit,
  dependency audit, unit and architecture tests, PostgreSQL integration/db
  tests, concurrency proof suite, least-privilege runtime role proof, fresh and
  upgrade migration chains, OpenAPI export, and final gate on both Python 3.12
  and 3.14.
- Local PostgreSQL integration tests and frontend typecheck/build were not
  runnable in Termux (no PostgreSQL server, no installed `node_modules`, and no
  package installation permitted); both were verified by CI above.

## Free Remediation of Remaining Blockers (2026-12-31)

Neon cutover was explicitly deferred; no Render/Neon infrastructure or database
configuration was changed in this work. Only free repository-side paths were
implemented and tested.

| Item | Status | Implementation | Free path / remaining operator action |
|---|---|---|---|
| F-30 D10/D1 retention scheduler | IMPLEMENTED (deployment evidence still BLOCKED) | `263ad18`: `.github/workflows/retention.yml` daily 03:15 UTC + `scripts/run_scheduled_retention.py`; shared heartbeat command in `iam/application/commands/heartbeat.py`; authenticated `POST /api/v1/operations/heartbeat` guarded by `mdm:imports.retention.manage`, accepting only `kind=retention` so automation cannot fabricate backup/restore/ingress evidence. `0476e42` placed the shared command in the transaction-owner boundary; `2231a0b` converted bare `ValueError` raises to coded `AppError` subclasses while preserving CLI compatibility. | No paid Render Cron Job. Add GitHub repository secrets `PYRB_LOGIN` (dedicated least-privilege retention operator), `PYRB_PASSWORD`, `PYRB_ORGANIZATION_ID`; optional vars `PYRB_BASE_URL` (default Render URL), `PYRB_RETENTION_DAYS` (default 30). Trigger `workflow_dispatch` once and verify Actions success + fresh `/operations` retention heartbeat. Systemd timer remains the Compose alternative. |
| F-19 branch authorization | ACCEPTED restriction, runtime guard added | `0cff68b`: branch create/activate commands serialize on organization lock and reject a second active branch (`org.single_branch_posture`); duplicate-code conflict precedence preserved; README/error facade updated. | No platform cost. Multi-branch operation still requires ADR-029 branch-scoped grants; direct DB inserts remain a schema escape hatch until an approved migration constraint. |
| F-31 restore drill | BLOCKED (free runbook ready) | `docs/guides/backup-recovery.md`: free local PostgreSQL 17 restore drill from Render logical export/backup, checks/RTO/RPO evidence fields, and honest note that no $0 path exists if current Render plan exposes no export (self-hosted Postgres/pg_dump then required). Neon free path documented as deferred. | Operator must download/export current DB, restore locally, verify, record measured RPO/RTO and `restore_drill` heartbeat. No second paid Render DB required when export is available. |
| F-32 external monitoring/alerting | BLOCKED (free guidance ready) | `docs/guides/deployment.md`: free uptime monitor for `/healthz` + `/readyz`, free Healthchecks.io dead-man's-switch for nightly backup/retention, free email/Discord/Slack webhooks, GitHub Actions failure emails; test one real alert and record evidence. | Operator must create free monitor/checks, configure alert destination, test delivery, and record observability evidence; `/operations` remains evidence only. |
| Live `/operations` UI smoke + production heartbeats | Outstanding operator action | Contract/auth tests and frontend CI build pass; D11 probe verified; retention heartbeat endpoint now available. | Sign in with `audit:events.read` user in browser, verify `/operations`, record ingress/retention/restore/backup heartbeats via Render Shell or the retention workflow. No production credentials were used by the agent. |

### Verification

- Local targeted tests (Termux, no PostgreSQL/argon2): `pytest
  tests/architecture/test_api_error_contract.py
  tests/architecture/test_commit_ownership.py
  tests/architecture/test_operations_contract.py
  tests/architecture/test_deployment_artifacts.py
  tests/architecture/test_route_authorization.py
  tests/architecture/test_docs_consistency.py
  tests/unit/iam/test_scheduled_retention_workflow.py
  tests/unit/iam/test_operations_status_classification.py -q` → **39 passed**;
  `ruff check`/`ruff format --check` and `git diff --check` clean on touched
  files.
- **CI run `52923356374` on commit `2231a0b` — SUCCESS** on Python 3.12.16 and
  3.14.11 + PostgreSQL 17 + frontend:
  - Unit/architecture **653 passed**; integration/db **596 passed**;
    concurrency **111 passed**; populated legacy upgrade **8 passed**;
    marker-union **1355/1355 executed, 0 skipped/xfailed**.
  - Frontend typecheck/build, repeated provisioning, least-privilege proof,
    migration chains, OpenAPI export, and deployment validation steps passed.
  - New real-PostgreSQL coverage: retention heartbeat route auth/403/foreign-org
    and retention-only validation + audit freshness; single-branch create/
    reactivate guard; scheduled retention script unit tests; workflow/route
    architecture assertions.
- Documentation commit following `2231a0b` updates `STATUS.md`,
  `PHASE2-DECISIONS.md`, `PHASE3-GATES.md`, audit report/checklist, backup
  runbook, and this register; final CI is recorded in the final handoff.
- Remaining verdict unchanged: **Phase 3 NOT READY** until F-30 production
  schedule/heartbeat, F-31 restore drill, F-32 alert delivery, authenticated UI
  smoke/heartbeat, and ADR-029 decision/implementation for multi-branch are
  completed by the operator. D11 remains verified. Phase 4 has not started.

### Retention heartbeat 422 follow-up (2027-01-02)

- **Observed failure:** workflow run `53255503252` on `867b3ad` succeeded at
  login, CSRF, and retention purge (`retention_ok older_than_days=30 purged=0
  expired=0 rows_cleared=0`) but then logged
  `heartbeat_failed outcome=success http_status=422`. Zero rows purged is a
  valid successful run.
- **Confirmed root cause:** `scripts/run_scheduled_retention.py` called
  `POST /api/v1/operations/heartbeat` without the `org_id` query parameter
  required by `require_permission()` for organization-scoped authorization.
  The API validation was correct; no API validation was loosened. The secrets,
  login, and CSRF path were working.
- **Fix commit:** `2e825c1` — build the heartbeat URL with
  `urllib.parse.urlencode({"org_id": org_id})` for success and failed heartbeat
  attempts; update unit tests to assert the exact heartbeat query string and
  preserve credential redaction.
- **Tests/CI:** local focused tests
  `pytest tests/unit/iam/test_scheduled_retention_workflow.py -q` → **4
  passed**; `ruff check`/`format` clean. GitHub Actions CI run `53257104840` on
  `2e825c1` — **SUCCESS** on Python 3.12/3.14 + PostgreSQL 17 + frontend:
  **653 unit/architecture, 596 integration/db, 111 concurrency, 8 legacy
  upgrade, marker-union 1355/1355**. Render auto-deployed `2e825c1` live to
  `pyrb-api` (`dep-dcs99ao473hc73fmhoog`, finished `06:10:26Z`), `pyrb-web`
  (`dep-dcs99ao473hc73fmhotg`), and `pyrb-worker` (`dep-dcs99ao473hc73fmhp00`).
- **Operator follow-up:** re-run the retention workflow after the fix to verify
  a fresh `retention` heartbeat appears in `/operations` (the failed workflow
  had a successful purge but no recorded heartbeat).
