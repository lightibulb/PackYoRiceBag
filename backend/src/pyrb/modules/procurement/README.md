# Procurement module (P3.1 + P3.2 + P3.3)

Commercial commitment layer (P3.1), the gate-entry and weighbridge operations
foundation (P3.2), and quality inspection with commercial deductions (P3.3) for
PackYoRiceBag at Pakistani rice mills.

P3.1 (migration 0036): supplier procurement contracts and purchase orders with
live allocation, snapshots, idempotency, and org-scoped permissions.

P3.2 (migration 0037): gate entries, weighbridge stations, weighbridge tickets,
individual loaded/empty weighment events, physical net load, controlled reweigh,
finalization, voiding, numbering, idempotency, concurrency, audit, permissions,
and bounded operational queries.

P3.3 (migration 0038): quality parameter definitions, versioned quality
specifications and requirement thresholds, versioned typed deduction policies,
samples, append-only observations with controlled correction, deterministic
quality evaluations with full calculation provenance, and one authoritative
quality decision per completed inspection with reinspection/voiding/override
controls.

**Not implemented here:** purchase receipts, inventory movements, lots, supplier
payments, AP/GL postings, tax, settlement, hardware/lab integration
(ANPR/RFID/GPS), workflow engines, fleet management, P3.4/P3.5.

## Central invariant (P3.2)

- A gate entry establishes a visit.
- A weighment establishes a measurement.
- A finalized ticket establishes physical net load.
- None of these independently establishes quality acceptance, payable quantity,
  or inventory ownership.

## Schema and tables (migration 0037, schema `procurement`)

P3.1 tables remain: `contract`, `contract_line`, `contract_revision`,
`purchase_order`, `purchase_order_line`, `document_sequence`, `idempotency_record`.

P3.2 adds four tables:

- `weighbridge_station` — org, branch, unique org code, name, `is_active`.
  Composite FK to `org.branch` (organization_id, branch_id).
- `gate_entry` — org, branch, `GE-YYYY-NNNNNN`, vehicle display + normalized
  registration, optional vehicle type/trailer/transporter/supplier/contract/PO/
  PO line/expected product/variant, entry purpose, remarks, statuses
  `registered`/`weighing`/`weighment_completed`/`departed`/`cancelled`,
  arrival/departure/cancellation metadata, `version`.
  Partial unique index `uq_gate_entry_active_vehicle` on
  (organization_id, branch_id, vehicle_registration_normalized) where status is
  not departed/cancelled: one active visit per vehicle per branch.
- `weighbridge_ticket` — org, branch, `WT-YYYY-NNNNNN`, one non-voided ticket
  per gate entry, station, replacement link, finalized loaded/empty/net canonical
  results, void metadata, `version`.
  Partial unique index `uq_weighbridge_ticket_one_active_per_entry` where status
  is not voided; partial unique `uq_weighbridge_ticket_one_replacement` where
  `replaces_ticket_id` IS NOT NULL.
- `weighment_event` — org, branch, ticket, gate entry, station, role
  `loaded`/`empty`, sequence per ticket, original `NUMERIC(18,3)` weight,
  snapshotted unit code/factor, dimension `mass`, canonical KG `NUMERIC(18,12)`,
  `is_active`, supersedes/self-FK + reweigh reason, measured_at/recorded_at,
  recorded_by. Partial unique index `uq_weighment_event_active_role` on
  (ticket_id, measurement_role) where `is_active`.
- Circular ticket↔event FKs (`loaded_weighment_event_id`,
  `empty_weighment_event_id`) added via `ALTER TABLE` after both tables exist.

All tables use org-scoped composite FKs binding child and parent in the same
organization and branch (ADR-014). `branch_id` is required and validated against
the active organization branch. No ORM relationships are declared; explicit
loading only.

`document_sequence` CHECK extended to allow `contract`, `purchase_order`,
`gate_entry`, `weighbridge_ticket`; numbers are `PC-`/`PO-`/`GE-`/`WT-` with
`YYYY-NNNNNN`, atomic per-org/document-type/year counter via
`INSERT ... ON CONFLICT ... RETURNING`, never reused including cancelled
documents.

## Lifecycle state machines

### Gate entry (visit)

```
registered -> weighing -> weighment_completed -> departed
registered -> departed / cancelled
weighing -> departed
weighment_completed -> weighing   (controlled void-and-replace path)
```

- `registered`: vehicle has arrived; no ticket yet.
- `weighing`: first measurement recorded on the gate's ticket.
- `weighment_completed`: ticket finalized; both loaded and empty measurements
  present.
- `departed`: vehicle left the mill (terminal).
- `cancelled`: unweighed visit cancelled with a reason (terminal).

A cancelled/departed visit cannot be edited or re-opened. A visit may exist
without a finalized ticket; a vehicle that leaves without completing weighing is
recorded as departed/cancelled with no zero-weight ticket fabricated.

#### Gate-entry transition matrix

| From | To | Permission | Preconditions | Audit | Failure |
|---|---|---|---|---|---|
| registered | weighing | `weighbridge_tickets.weigh` | first active measurement on the visit's ticket; visit not departed/cancelled | `procurement.weighment.recorded` (side effect reflected in ticket status) | 409 invalid transition after departure/cancellation |
| registered | departed | `gate_entries.depart` | visit exists; optional `expected_version` | `procurement.gate_entry.departed` | 409 invalid transition/version |
| registered | cancelled | `gate_entries.register` | no active ticket; required reason | `procurement.gate_entry.cancelled` | 409 active ticket/version |
| weighing | weighment_completed | `weighbridge_tickets.finalize` | active loaded+empty pair; loaded > empty; visit not ended | `procurement.weighbridge_ticket.finalized` | 409/422 missing/pair/transition/version |
| weighing | departed | `gate_entries.depart` | incomplete visit allowed | `procurement.gate_entry.departed` | none beyond version |
| weighment_completed | departed | `gate_entries.depart` | finalized or voided ticket retained | `procurement.gate_entry.departed` | none beyond version |
| weighment_completed | weighing | `weighbridge_tickets.void` (on the finalized ticket) | non-empty void reason; on-site visit | `procurement.weighbridge_ticket.voided` | 409/422 |

No other gate transitions exist. Status is never settable through an update
endpoint.

#### Incomplete / abandoned visits

- Departure is allowed from `registered`, `weighing`, or `weighment_completed`.
- A vehicle that leaves before finalization leaves an unfinished ticket and an
  incomplete visit; the system never fabricates a second measurement or a
  zero-weight ticket.
- `GET /gate-entries/incomplete` lists departed/cancelled visits without a
  finalized ticket (permission `procurement:operations.read`).
- Cancellation is only allowed for `registered` visits with no active ticket; a
  departed/cancelled visit cannot be reopened.

#### Vehicle configuration consistency

- `loaded` and `empty` measurements are always paired inside one ticket, one
  gate-entry visit, one organization, and one branch. There is no API that can
  pair events from different visits.
- Vehicle identity fields (`vehicle_registration`, `trailer_registration`,
  `vehicle_type`, transporter, procurement references) are editable only while
  the gate entry is `registered` and has no active ticket. After the first
  measurement the visit is `weighing` and identity is locked, so both readings
  belong to the same documented vehicle configuration.
- The ticket and its events retain `gate_entry_id`; provenance is never rewritten.

### Weighbridge ticket

```
open -> first_weighment_recorded -> ready_for_finalization -> finalized
any non-voided state -> voided
```

- `open`: ticket created, no measurements.
- `first_weighment_recorded`: exactly one active measurement (loaded or empty).
- `ready_for_finalization`: both loaded and empty active measurements present.
- `finalized`: net load computed and locked; terminal for ordinary edits.
- `voided`: terminal; preserves the ticket and its measurements; reason required.

Reweigh is pre-finalization only: supersedes the active measurement for a role
rather than overwriting it. Measurements, reweighs, and finalization are refused
once the visit has departed or been cancelled; departure serializes against
ticket mutations on the gate-entry row lock. Voiding a ticket clears the
`is_active` flag on its measurements (rows are preserved), so voided readings
can never be consumed as active evidence.

Ticket transitions are audited through the action that causes them: create
(`open`), each measurement (`first_weighment_recorded`/`ready_for_finalization`),
finalize (`finalized`), and void (`voided`). There is no ordinary ticket-update
endpoint; finalized measurements can only be changed by void-and-replacement.

### Weighment event (measurement)

- One row per actual recorded measurement; append-only.
- `sequence_no` per ticket; role `loaded` or `empty`; at most one active event
  per role per ticket (partial unique index).
- Original `weight_value` and snapshotted `unit_code_snapshot` /
  `unit_factor_snapshot` are preserved forever. Reweigh deactivates the prior
  event (`is_active = false`), links `supersedes_event_id`, records
  `reweigh_reason`, and inserts a new active event.
- The event carries provenance (`recorded_by_id`, `recorded_at`,
  `measured_at`, `entry_source='manual'`); idempotency linkage is via
  `procurement.idempotency_record.resource_id` (there is no idempotency column
  on the event itself).

## Loaded-first and empty-first workflows

Either measurement may be recorded first; roles are explicit, never inferred
from order.

Loaded-first (paddy delivery):
- Loaded: 18,000 kg; empty: 8,000 kg → net load 10,000 kg.

Empty-first (vehicle weighed before loading):
- Empty: 7,500 kg; loaded: 17,800 kg → net load 10,300 kg.

The sequence is handled identically: ticket moves open → first → ready →
finalized regardless of which role arrives first.

## Measurement precision and units

- Input weights: finite positive decimals, scale ≤ 3, below `10^12`; floats and
  booleans rejected. Stored `NUMERIC(18,3)` in the recorded unit.
- Unit factor snapshot `NUMERIC(24,12)` copied at measurement time from the
  active mass-dimension unit (`P2.3` `factor_to_canonical`).
- Canonical mass weight: Decimal context 28, one final quantize to scale 12
  `ROUND_HALF_EVEN`, expressed in the mass canonical unit (`KG`).
- Ticket net load = loaded canonical − empty canonical (exact at scale 12).
- Loaded must be strictly greater than empty; `loaded <= empty` is rejected at
  finalization — never silently swapped or absolute-valued.
- Unit must be active and have dimension `mass`; count/piece units are
  incompatible (`procurement.measurement_unit_incompatible`).

## Measurement time and backdating policy

- `measured_at` is the actual measurement time supplied by the operator; it is
  not trusted as an audit timestamp.
- `recorded_at` is the server recording time (`now()`), and audit `occurred_at`
  is server-generated. These are authoritative for provenance.
- Policy enforced by `weighbridge_tickets.weigh`/`.reweigh`:
  - `measured_at` may not be in the future (hard rejection).
  - `measured_at` must fall at/after the gate arrival, with a 60-second
    clock-skew tolerance.
  - A reweigh must not precede the active measurement it supersedes (60-second
    tolerance).
  - Loaded/empty order is by explicit role, not by timestamp; empty-first and
    loaded-first visits both permit the two measurements to occur in either
    real-time order.
- Backdated manual measurements are therefore supported only within the open
  visit window (arrival → now) under the same weigh/reweigh permission. There is
  no separate backdating approval role; violations return
  `422 procurement.measurement_sequence_invalid`.

## Historical conversion strategy

The conversion basis (`unit_code_snapshot` + `unit_factor_snapshot`) is
snapshotted on every weighment event. P2.3 unit definitions are immutable
(DB trigger rejects factor changes); a later configuration change means
deactivating an old unit and introducing a new conversion. Historical tickets
retain their snapshotted basis, so canonical weight and net load remain exactly
as computed at measurement time.

## Reweigh and correction policy

- Original measurements are never overwritten or deleted.
- A controlled reweigh (permission `weighbridge_tickets.reweigh`, pre-finalization
  only, while the visit is on-site) deactivates the active event for the role,
  records `supersedes_event_id` and `reweigh_reason`, and inserts a new active
  event.
- Finalization uses only active events; the replacement reading is authoritative.
- Audit history identifies both the original recording and the reweigh/supersede
  actions (`procurement.weighment.recorded`, `.reweighed`, `.superseded`).
- Ordinary PATCH cannot rewrite finalized measurements; finalized tickets are
  protected from ordinary edits.

### Correction rules

| Field group | Before weighing (`registered`, no ticket) | After weighing starts / ticket active | After finalization |
|---|---|---|---|
| Vehicle identity, trailer, transporter | editable via `PATCH /gate-entries/{id}` | locked (409) | locked |
| Supplier/contract/PO/line/product references | editable via `PATCH` (validated) | locked (409) | locked |
| Entry purpose / remarks | editable | locked while a ticket is active (409) | locked |
| Measurement weight/unit/time | n/a | controlled reweigh only (never PATCH) | void-and-replacement only |
| Status, numbers, net weight, actors | never request-writable | never request-writable | never request-writable |

Unknown request fields are rejected (`extra="forbid"`) so protected/calculated
values cannot be smuggled in.

## Voiding and replacement policy

- `void` (permission `weighbridge_tickets.void`) sets status `voided` with a
  non-empty reason and voided metadata; preserves the ticket and its
  measurements; prevents subsequent finalization/reweigh. Voiding a finalized
  ticket returns an on-site `weighment_completed` visit to `weighing` so a
  replacement can be weighed.
- A replacement ticket (`weighbridge_tickets.create` with `replaces_ticket_id`)
  requires a voided source ticket on the same gate entry, no existing
  replacement, and an active (on-site) gate-entry visit. At most one replacement
  per source ticket; replacement creation records
  `procurement.weighbridge_ticket.replacement_created`.
- Document numbers are never reused.
- A ticketed visit is bound to **one** weighbridge station; cross-station
  first/second weighing is not supported in P3.2. If a future approved
  workflow needs multiple stations, both must be same-branch and the aggregate
  must be extended explicitly (not improvised).

## Procurement reference rules

A gate entry may optionally reference one supplier party, one approved contract,
one approved/issued purchase order, one PO line, and expected product/variant.
Validation checks org, branch, supplier consistency, contract ↔ PO consistency,
and product ↔ PO/line consistency. Gate entries never create, approve, cancel,
allocate, release, or fulfil commercial documents.

- Supplier, contract, PO, line, and product references must belong to the same
  organization and branch as the gate entry.
- A gate entry may not reference one supplier while its linked PO belongs to
  another.
- Cancelled contract/PO after registration: historical association preserved;
  new associations/updates reject ineligible commitments; the existing visit may
  continue physical weighing.
- P3.2 never mutates P3.1 allocation or totals.

## Organization and branch isolation

Every gate entry, station, ticket, and measurement belongs to one organization
and one branch. Reads and writes are org-scoped; a foreign document is
indistinguishable from a missing one (404). A station from another branch is
rejected even within the same organization (`procurement.station_branch_mismatch`);
composite FKs enforce station/ticket/gate-entry branch agreement at the database
level. Cross-organization retrieval of ticket/measurement history is not possible.

Inherited P3.1/P1.2 limitation: capabilities are **organization-scoped**; there
is no branch-level grant provisioning yet (ADR-029 / D12 B3). P3.2 therefore
validates that referenced documents belong to the supplied branch, but it
cannot restrict a user to only some branches within the organization. This is a
platform authorization gap, not a P3.2 document-scope bypass.

## Document numbering

- Gate entries: `GE-YYYY-NNNNNN`; weighbridge tickets: `WT-YYYY-NNNNNN`.
- Atomic per-org/document-type/year counter via `document_sequence`;
  concurrency-safe; rollback returns the number; cancelled numbers never reused.
- No `MAX(number)+1`.
- A numbering gap (for example after a rolled-back transaction or an operator
  correction) is not data corruption and must not be “repaired” by reusing a
  number. Internal UUIDs remain independent of display numbers.

## Idempotency

Create/register, depart, ticket create, measurement, reweigh, finalize, and void
accept an optional `Idempotency-Key` header (1–128 chars), scoped by
organization and operation. A repeated request with the same key and identical
payload returns the existing result without a second business event; a differing
payload raises `409 procurement.idempotency_conflict`. The key is never derived
from vehicle registration or measurement value alone (two legitimate
measurements can have identical weights). Concurrent identical retries re-check
the idempotency record after acquiring the aggregate lock, so only one business
event is created.

## Transaction and concurrency strategy

- One handler = one transaction (P0.1 rule 22); handlers commit, repositories
  never do. Audit events record in the caller's transaction and commit or roll
  back with the operation.
- Lock order: active org FOR SHARE (`require_active_organization`) → gate entry
  FOR UPDATE → ticket FOR UPDATE (`populate_existing=True`). Every ticket
  mutation locks the gate entry before the ticket, serializing against departure
  and against other ticket mutations.
- Database-level partial unique indexes enforce visit/ticket/role invariants
  even under concurrency; handler pre-checks provide clear domain errors.
- Concurrent finalization/void/reweigh serialize on the gate/ticket row locks.
  Interleaving-independent invariants: one active measurement per role; one
  effective finalization; a finalized ticket either retains its consistent
  authoritative pair or is voided; no measurement/reweigh/finalization after
  departure; reweigh-vs-finalize yields a finalized ticket consistent with the
  active measurement pair (replacement reading if reweigh won, original if
  finalization won).
- All ticket and gate mutations increment the aggregate `version` (create=0;
  measurement/reweigh/finalize/void and gate status side effects increment).
  `expected_version` is accepted on update/cancel/depart/finalize; a mismatch is
  `409 procurement.version_conflict`. Measurement/reweigh have no optimistic
  version parameter because they are serialized on the aggregate lock.
- No automatic transaction retries. Conflicting operations return a coded 409
  (`invalid_transition`, `ticket_already_finalized`, `ticket_voided`,
  `active_ticket_conflict`, `measurement_role_conflict`, `version_conflict`,
  `idempotency_conflict`) and the caller decides whether to re-read and retry.

## Permission requirements (12, org-scoped, seeded by migration 0037)

- `procurement:gate_entries.read` — list/view gate entries.
- `procurement:gate_entries.register` — register, update, cancel gate entries
  and procurement references.
- `procurement:gate_entries.depart` — record vehicle departure.
- `procurement:weighbridge_stations.read` — list/view stations.
- `procurement:weighbridge_stations.manage` — create/update/activate/deactivate.
- `procurement:weighbridge_tickets.read` — list/view tickets and measurement history.
- `procurement:weighbridge_tickets.create` — create tickets and replacements.
- `procurement:weighbridge_tickets.weigh` — record loaded/empty measurements.
- `procurement:weighbridge_tickets.reweigh` — controlled reweigh superseding a measurement.
- `procurement:weighbridge_tickets.finalize` — finalize and calculate net load.
- `procurement:weighbridge_tickets.void` — void a ticket with a reason.
- `procurement:operations.read` — bounded operational queries (incomplete visits).

All are non-platform and attached to `org_admin` by bootstrap. Permission count
is 107 across all modules (100 org-scoped, 7 platform-scoped).

## API usage (prefix `/api/v1/procurement`, `org_id` query param + session cookie + CSRF)

Weighbridge stations:
- `POST /weighbridge-stations` (create), `GET /weighbridge-stations` (list,
  filters branch/is_active/code), `GET /weighbridge-stations/{id}`,
- `PATCH /weighbridge-stations/{id}` (name only),
- `POST /weighbridge-stations/{id}/activate`, `.../deactivate`.

Gate entries:
- `POST /gate-entries` (register, optional `Idempotency-Key`),
- `GET /gate-entries` (list, filters branch/supplier/transporter/`status` or
  repeated `statuses`/number/vehicle/contract/PO/arrival range),
- `GET /gate-entries/incomplete` (departed/cancelled without a finalized ticket;
  `operations.read`; static path declared before `{id}`),
- `GET /gate-entries/{id}/detail` (gate entry + active ticket + bounded
  measurements),
- `GET /gate-entries/{id}`,
- `PATCH /gate-entries/{id}` (identity/references before weighing; `expected_version`),
- `POST /gate-entries/{id}/cancel` (reason; unweighed only),
- `POST /gate-entries/{id}/depart` (optional `Idempotency-Key`, `expected_version`).

Tickets:
- `POST /tickets` (create, optional `Idempotency-Key`; `replaces_ticket_id` optional),
- `GET /tickets` (filters incl. `status` or repeated `statuses`, finalized/voided
  ranges),
- `GET /tickets/{id}`,
- `GET /tickets/{id}/replacement` (replacement ticket for a source ticket, 404 if none),
- `GET /tickets/{id}/detail` (ticket + gate entry + bounded measurements;
  `limit`/`offset`, max 200),
- `GET /tickets/{id}/measurements` (bounded history; `limit`/`offset`, max 200;
  never unbounded),
- `POST /tickets/{id}/measurements` (record; optional `Idempotency-Key`),
- `POST /tickets/{id}/reweigh` (controlled, reason; optional `Idempotency-Key`),
- `POST /tickets/{id}/finalize` (optional `Idempotency-Key`, `expected_version`),
- `POST /tickets/{id}/void` (reason; optional `Idempotency-Key`).

Decimal weights serialize as JSON strings; never binary floats. Protected fields
(ids, numbers, status, version, actors, timestamps) are absent from request
models and unknown request fields are rejected, so mass assignment is impossible
by construction. Errors are RFC 9457 problem documents with `procurement.*`
codes.

### Operational query examples

- Vehicles on site: `GET /gate-entries?statuses=registered&statuses=weighing&statuses=weighment_completed`.
- Awaiting first weighing: `GET /gate-entries?status=registered`.
- Awaiting second weighing: `GET /tickets?status=first_weighment_recorded`.
- Awaiting finalization: `GET /tickets?status=ready_for_finalization`.
- Finalized/voided in a range: `GET /tickets?finalized_from=...&finalized_to=...`
  or `status=voided` with `voided_from`/`voided_to`.
- Incomplete/abandoned: `GET /gate-entries/incomplete`.

All list calls are bounded (`limit` ≤ 200) with deterministic ordering.

## Audit behavior

Every write and its audit event commit atomically under `CATEGORY_BUSINESS`.
Actions: gate_entry registered/**arrived**/updated/departed/cancelled,
weighbridge_station created/updated/activated/deactivated,
weighbridge_ticket created/finalized/voided/replacement_created,
weighment recorded/reweighed/superseded. Audit payloads carry document number,
status, ids, branch and changed fields — no unnecessary personal data.
`audit.event.org_id` and `audit.event.branch_id` are populated for every P3.2
action. P3.2 write actions record `outcome=success`; requests denied before the
handler (authentication/permission) are rejected by the platform access-control
path and are not P3.2 business-audit events.

## P3.3 and P3.4 integration boundaries

P3.2 owns physical weighing evidence only. Downstream consumers (quality
inspection, deductions, receipts, inventory, lots, payments, accounting) must
treat a finalized ticket's `net_load_weight` as a measurement fact, not as
quality acceptance or payable quantity. P3.3 will interpret quality (moisture,
impurities, specifications) and approved commercial deductions using finalized
P3.2 tickets as its measurement foundation, distinguishing physical net load
from quality-adjusted commercial quantities.

Handoff contract for P3.3/P3.4:

- Eligible state: only a **`finalized`** ticket (never `open`,
  `first_weighment_recorded`, or `ready_for_finalization`).
- Stable identity: ticket `id` and `ticket_number` are immutable; the ticket
  retains `gate_entry_id`, `branch_id`, supplier/contract/PO references via the
  gate entry, `net_load_weight`, `net_load_unit_code`, and committed
  `loaded_weighment_event_id`/`empty_weighment_event_id`.
- Void/replacement: a voided ticket is never eligible; replacement tickets have
  a new id and `replaces_ticket_id` pointing at the voided source. Downstream
  references must store the exact finalized ticket id and re-check status before
  acting; a source may have at most one replacement.
- Superseded evidence: reweigh supersedes a measurement inside the same ticket;
  finalization pins the authoritative loaded/empty event ids and canonical
  weights. Downstream must use the finalized ticket fields, not arbitrary
  `is_active` event queries.
- Future safety: when a downstream record references a finalized ticket, it must
  enforce a stable foreign reference and treat voiding as invalidation evidence
  (never silently rewrite downstream history). P3.2 deliberately provides no
  hook that auto-creates receipts, inventory movements, or accounting postings.

## P3.3 deliberate bounded model and unsupported cases

The quality model is intentionally bounded to explicit percentage-point
observations and typed commercial deductions:

- Quality parameters support only `value_kind='percentage'` (percentage points,
  0..100, scale <=6). Mass-basis impurity/foreign-material observations,
  arbitrary measurement dimensions/units on observations, conversion between
  percentage and mass bases, and device/automatic capture labels are not
  implemented; unsupported fields are rejected rather than silently
  reinterpreted as percentages.
- Applicable product categories are not applied to parameter/specification
  selection; specifications scope by organization/branch, optional contract, and
  optional product. Parameter definitions have no separate revision number;
  code/value kind/range/scale are immutable and descriptive/active fields are
  editable (with deactivation blocked while referenced).
- If a packaging policy applies without explicit `packaging_quantity` evidence,
  evaluation fails closed with `422 procurement.missing_required_observation`
  and no packaging deduction/zero adjustment is invented. The operator must
  supply evidence; packaging tare is configured as canonical KG per package
  rather than through a P2.3 UoM conversion.
- P3.1 free-text contract terms are never parsed as executable rules; explicit
  P3.3 specifications provide contractual precedence. Amendment adoption is
  explicit (reinspection with an active `specification_id`, or controlled void
  plus new inspection), never silent.
- Branch-level grant provisioning remains deferred (ADR-029 / D12 B3):
  capabilities are organization-scoped while every document/reference validates
  branch consistency. Pre-handler authentication/permission denials remain
  platform access-control events, not P3.3 business-audit events.

## Deliberate optional omissions

These are allowed optional concepts from the brief, not hidden behaviour:
driver identity/document capture (not operationally required and intentionally
avoided), vehicle master/fleet records, station physical-location reference,
station capacity/resolution/calibration, hardware/ANPR/RFID/GPS integration,
cross-station weighing, and any quality/receipts/inventory/accounting logic.

## Worked example (rice mill, paddy)

1. Operator registers gate entry `GE-2026-000001` for truck `LA-1234`, loaded,
   supplier Paddy Supplier A, contract C-2026-..., PO PO-2026-..., expected
   product Paddy.
2. Ticket `WT-2026-000001` created at station `WB-01` (Branch B1).
3. Loaded measurement: 18,000 kg (KG). Ticket → `first_weighment_recorded`;
   gate → `weighing`.
4. Empty measurement: 8,000 kg (KG). Ticket → `ready_for_finalization`;
   gate → `weighment_completed`.
5. Finalize: net load = 10,000 kg KG. Ticket → `finalized`; gate stays
   `weighment_completed` until departure.
6. Departure recorded: gate → `departed`.
No inventory, payable, or quality record is created in P3.2.


---

# P3.3 — Quality Inspection & Procurement Deductions (migration 0038)

## Central invariant

- P3.2 establishes physical net load.
- P3.3 establishes measured quality and a quality-adjusted **commercial**
  quantity through an explicit policy version.
- A quality decision establishes acceptance eligibility only.
- None of these independently creates inventory, a purchase receipt, or a
  supplier payable. Physical net load is never overwritten by a deduction.

## Domain model (schema `procurement`, migrations 0038/0039/0040)

- `quality_parameter` — org-scoped percentage parameter definition: code, name,
  description, `value_kind='percentage'` (only supported kind), accepted
  `min_value`/`max_value` (0..100), `decimal_places` (0..6), measurement method,
  `is_active`. Descriptive fields and active status are editable; code/range/
  scale are immutable after creation. Deactivation is blocked with
  `409 procurement.quality_parameter_in_use` while any non-retired
  specification requirement references the parameter.
- `deduction_policy` — versioned policy (`code` + `policy_version`) with
  `policy_type`, optional parameter, reference value, calculation basis,
  fixed-mass/packaging parameters, rounding scale (0..12, mode `half_even`),
  `affects` (`commercial_quantity` or `both`), effective dates, lifecycle status
  (`draft`/`approved`/`active`/`retired`), approval metadata, optimistic
  `version`.
- `quality_specification` — versioned specification (`code` + `spec_version`)
  optionally branch/contract/product scoped, effective dates, packaging policy
  reference, lifecycle status, approval metadata, optimistic `version`.
- `quality_specification_requirement` — ordered requirement per parameter:
  reference value, `min_acceptable`, `max_acceptable`, `warning_threshold`,
  `rejection_threshold`, `required`, optional `deduction_policy_id`.
Migration 0040 narrows the partial unique active-inspection index to
in-progress states (`draft`/`sampling`/`ready_for_evaluation`) so an explicit
pre-finalization reinspection draft can coexist with an evaluated/pending-review
source while the source is superseded atomically; the application still enforces
one active inspection per ticket and one authoritative decision per ticket.
Migration 0039 adds `designated_sample_reason` and database triggers enforcing
historical document immutability: approved/active/retired specifications and
policies cannot have core fields changed or be deleted; requirements are
draft-only insert/update/delete; parameter definition core fields are immutable;
samples/evaluations/deduction lines are append-only; observations allow only
active -> inactive deactivation; decisions allow only authoritative -> superseded
deactivation.

- `quality_inspection` — org/branch-scoped visit-level assessment linked to a
  finalized ticket and gate entry; snapshots supplier/product/contract/PO/line
  references from the gate entry; pins one specification version; status,
  inspection date/time, designated authoritative sample, current evaluation,
  reinspection linkage, supersession/void/finalization metadata, optimistic
  `version`, `QI-YYYY-NNNNNN`.
- `quality_sample` — sequence per inspection, collection time/actor, notes.
- `quality_observation` — append-only sample/parameter percentage reading,
  measurement method/time, active flag, self-FK `supersedes_observation_id`,
  correction reason. One active observation per sample+parameter.
- `quality_evaluation` — immutable calculation snapshot per inspection, sequence
  number, pinned specification, physical net load snapshot, total deduction,
  quality-adjusted quantity, recommendation, mandatory-rejection flag, warnings,
  calculation algorithm version, inputs JSONB, specification/policy JSONB
  snapshot, actor/time. One physical net load = one authoritative input.
- `quality_evaluation_deduction` — per-rule line: stable `rule_key`, policy
  version/type, parameter, calculation basis, basis quantity, unrounded amount
  text, rounded deduction, explanation, effect.
- `quality_decision` — one decision per inspection, authoritative-per-ticket
  partial unique index, outcome, calculated recommendation snapshot, reason,
  override fields, decision actor/time, supersession metadata.

All tables use organization-scoped composite foreign keys; branch-scoped
records bind to same-branch parents. Historical rows are never physically
deleted.

## Percentage representation and numeric policy

- Quality values are **percentage points**: `18` or `18.000000` means 18%.
  `0.18` is 0.18 percentage points, not a fraction; callers must send the
  intended representation. Percent-suffixed text (`18%`), exponent forms,
  binary floats, booleans, NaN/Infinity, negative values, >100, and excess
  scale are rejected (`422 procurement.invalid_percentage`).
- Physical net load comes from the P3.2 finalized ticket as canonical KG at
  scale 12 and is never recalculated from client input.
- Intermediates use Decimal context precision 28. Each deduction line is
  quantized `ROUND_HALF_EVEN` at the policy rounding scale (default 12). Final
  total/adjusted quantities are exact at scale 12. No premature rounding.
- `max_acceptable` is inclusive; `warning_threshold` triggers only when strictly
  exceeded; `rejection_threshold` triggers only when strictly exceeded; below
  `min_acceptable` is a mandatory rejection. A value equal to the maximum
  acceptable or rejection threshold is therefore not rejected by that boundary.
- No negative deduction, no deduction above its basis, no negative adjusted
  quantity, no silent clamping.

## Supported deduction policies and formulas

Only these explicit policy types are supported; arbitrary formulas are rejected
(`procurement.unsupported_calculation_strategy`). These are illustrative test
and configuration options, not universal Pakistani rice-mill standards.

1. `no_deduction` — zero line retained for audit/reproducibility.
2. `moisture_direct_percentage_point` — basis `original_net_load`, reference
   moisture required (0..100):
   `deduction = net_load × max(0, observed_moisture − reference_moisture) / 100`.
   No bonus below reference.
3. `dry_matter_equivalent` — basis `original_net_load`, reference moisture
   required and strictly below 100 (zero denominator rejected). For observed
   moisture above reference:
   `reference_equivalent = net_load × (100 − observed) / (100 − reference)`;
   `deduction = max(0, net_load − reference_equivalent)`.
   Observed at 100% yields deduction = net load (adjusted 0); observed at or
   below reference yields zero deduction (no automatic bonus).
4. `impurity_percentage` — basis explicitly `original_net_load` or
   `remaining_after_previous`:
   `deduction = basis_quantity × observed_percentage / 100`.
5. `fixed_mass_deduction` — fixed canonical KG amount against an explicit
   basis; amount above basis is rejected.
6. `packaging_tare` — attached only as a specification `packaging_policy_id`,
   never as a requirement. Requires explicit evaluation input
   `packaging_quantity` (positive integer <= 1,000,000) and configured
   `tare_per_package_kg`; `deduction = packages × tare_per_package_kg` against
   original net load. Missing packaging evidence fails evaluation; bag count or
   weight is never invented. This is a commercial deduction, distinct from
   vehicle tare and physical packaging inventory.

Rejection thresholds remain requirement-level acceptance rules; `affects='both'`
also elevates a non-zero deduction to `requires_review`.

## Deduction composition and double-deduction prevention

- Requirements are evaluated in explicit `sequence_no` order; database row order
  is never relied upon.
- Independent deductions use `original_net_load` per rule. Sequential rules use
  `remaining_after_previous`, where the running quantity is reduced by each
  previously quantized deduction line.
- Every line has a stable `rule_key` (`policy:<policy_id>` or
  `packaging:<policy_id>`). Duplicate rule keys/policy versions are rejected by
  spec validation and the engine (`procurement.duplicate_deduction`).
- A specification may require each parameter once and has at most one packaging
  policy. Scoring already excludes a duplicate sample/parameter active row;
  voided/superseded evaluations are never current evidence.
- A single deduction above its basis raises `procurement.deduction_exceeds_basis`;
  combined deductions exceeding net load raise
  `procurement.negative_adjusted_quantity`. Neither is clamped to zero.

## Specification and policy lifecycles

Both documents: `draft -> approved -> active -> retired`; drafts and approved
versions may retire directly without activation, and retired is terminal.
Abandoned drafts can therefore be discarded with a retire reason instead of
permanently blocking policy retirement. Drafts are editable through draft-only
operations. Approved/active/retired versions are immutable; changes require a
new version (`.../new-version`). Only `active` specification versions and active,
effective deduction policy versions are eligible for **new evaluations** and
new inspections. An inspection that has already been evaluated retains its
pinned version for finalization and reproducibility even if that version is
retired afterward (retired rows remain readable; historical evidence is never
rewritten). A policy version referenced by any non-retired specification cannot
be retired (`procurement.deduction_policy_in_use`).

### Policy selection and precedence

1. **Contract delivery** (gate has `contract_id`): an active contract-specific
   specification matching the contract, branch, product (when specified), and
   inspection date is required. No product/org default is silently substituted.
   Multiple candidates -> `procurement.ambiguous_quality_policy`; none ->
   `procurement.missing_quality_specification`.
2. **Unscheduled/no contract**: unique active product-specific specification
   first, otherwise unique active organization default. Equal precedence
   ambiguity is rejected, never chosen by row order.
3. An explicit `specification_id` is validated for organization, branch,
   contract/product compatibility, active status, and effective dates; a
   foreign or incompatible identifier returns 404 without tenant disclosure.
4. P3.1 free-text commercial terms are **not** parsed as executable rules. The
   contract-scoped P3.3 specification is the explicit policy binding.

## Sampling, observations, and correction

- An inspection may have multiple samples. Observations are recorded per
  sample+parameter; the designated-sample selection reason is persisted on the
  inspection (`designated_sample_reason`) and in evaluation inputs; active
  observations are selected deterministically:
  - if `designated_sample_id` is set, only that sample's active observations
    are authoritative;
  - otherwise each required parameter must have exactly one active observation
    across samples; multiple active readings raise
    `procurement.conflicting_observation`; readings are never averaged.
- Missing required observations (or an observation needed by a deduction policy)
  prevent evaluation/finalization and identify missing parameter codes
  (`422 procurement.missing_required_observation`); missing is never zero.
- Observations are append-only. Controlled correction deactivates the previous
  row and inserts a new active row with `supersedes_observation_id` and a
  required reason; history is preserved. Corrections are allowed only before
  finalization and invalidate the current evaluation pointer (new evaluation
  required). Finalized observations cannot be corrected or added; use
  reinspection/void.
- No generic PATCH route rewrites measurements or observations.

## Inspection, evaluation, and decision lifecycles

Inspection states: `draft -> sampling -> ready_for_evaluation -> evaluated ->
pending_review -> finalized`, plus `superseded` and `voided` terminals.

| From | To | Trigger | Permission | Preconditions | Audit | Failure |
|---|---|---|---|---|---|---|
| — | draft | create inspection | `quality_inspections.create` | finalized/non-voided P3.2 ticket with active loaded/empty pair and positive net load; consistent commercial refs; unique active inspection per ticket | `quality_inspection.created` | 404 foreign ref, 409 ineligible/conflict, 422 ref |
| draft | sampling | record sample/observation (incomplete) | `quality_inspections.record` | inspection not terminal; new sample/observation invalidates stale evaluation | `quality_sample.recorded`, `quality_observation.recorded` | 409 finalized/observation conflict |
| sampling | ready_for_evaluation | all required observations cleanly resolved | `quality_inspections.record` | no missing/conflicting required observation | same | — |
| ready_for_evaluation | evaluated / pending_review | request evaluation | `quality_inspections.evaluate` | ticket still eligible; pinned spec effective; policies eligible; engine result persisted | `quality_evaluation.generated` | 409 ineligible/stale, 422 missing/basis/percent |
| evaluated | pending_review | submit for review | `quality_inspections.evaluate` | current evaluation exists | `quality_inspection.submitted_for_review` | 409 invalid transition |
| evaluated/pending_review | finalized | finalize decision | `quality_inspections.finalize` (+ `override` when required) | current evaluation recomputed and matched; authoritative outcome rules | `quality_decision.finalized` (+ `.rejected` / `quality_override.authorized` when applicable) | 409 finalized/voided/stale, 422 override reason |
| evaluated/pending_review/finalized | superseded | request reinspection | `quality_inspections.reinspect` | creates new draft inspection on same ticket, preserving pinned spec unless explicit active `specification_id` is supplied to adopt revised terms; marks original decision non-authoritative if present | `quality_reinspection.requested`, `quality_inspection.superseded` | 409 superseded/voided/invalid state/conflict |
| non-terminal/finalized | voided | void inspection | `quality_inspections.void` | reason required; deactivates authoritative decision if present (preserves row) | `quality_inspection.voided` | 409 superseded |

Evaluation is deterministic and independent of current mutable configuration:
it snapshots physical net load, original loaded/empty measurement weights,
units and factors, selected observation ids/values, designated sample/reason,
specification and policy versions/parameters/thresholds, calculation version,
deduction lines with unrounded and rounded amounts, warnings, recommendation,
and actor.
A new evaluation after correction preserves older evaluation rows.

Decision outcomes: `accepted`, `conditionally_accepted`, `rejected`,
`requires_review`. The calculated recommendation is stored separately and is
never overwritten by the decision.

- Ordinary finalize is allowed when the outcome equals the recommendation and
  no mandatory rejection is overridden.
- `conditionally_accepted` requires the override capability and a justification;
  the approver and timestamp are recorded in `override_authorized_by_id/at`
  (even when the outcome equals a conditional recommendation), and it is
  eligible for receiving only as an explicitly authorized decision. P1.2 has no
  separation-of-duties policy: the same actor may hold multiple capabilities;
  override/conditional actions are controlled by the dedicated capability,
  reason, preserved calculated recommendation, and audit trail.
- Any outcome different from the recommendation, or acceptance/conditional
  acceptance despite `mandatory_rejection`, requires the override capability and
  a documented override reason; `is_override`, `calculated_recommendation`, and
  override actor/time are recorded separately (`procurement.override_not_authorized`
  if unauthorized/missing reason; missing capability -> 403).
- `rejected` requires a reason and does not cancel the contract, alter P3.1
  allocation, void the ticket, create stock, or create a financial adjustment.
- Only one authoritative decision may exist per weighbridge ticket (partial
  unique index); reinspection/voiding marks previous decisions non-authoritative
  while preserving rows. Voiding a P3.2 weighbridge ticket also deactivates the
  authoritative quality decision for that ticket in the same transaction and
  records the count in ticket-void audit metadata; live receiving eligibility
  additionally rechecks the ticket status. History is preserved, never erased.
- `requires_review` is not receiving-eligible.

## P3.1 / P3.2 / P3.4 / P3.5 integration

- **P3.1:** evaluation reads ticket/gate supplier/product/contract/PO/line
  references and never changes contract status, ordered quantities, agreed
  prices, allocation, or receivables. Contract-specific quality terms are
  explicit P3.3 specifications; free-text `commercial_terms` remain text.
  Contract amendment after an inspection begins never silently changes the
  pinned specification. Adopting revised terms requires an explicit operation:
  either controlled void followed by a new inspection with the revised active
  specification, or `POST /quality-inspections/{id}/reinspect` with an explicit
  active `specification_id` (validated for branch/product/contract/effective
  dates); reinspection without `specification_id` preserves the original pinned
  specification.
- **Product reference resolution:** a product resolved from gate/PO/contract
  references is checked against linked contract/PO lines; multiple unresolved
  products are rejected. A visit with no product reference may be explicitly
  resolved on inspection creation by supplying an active goods `product_id`
  (and optional active variant); otherwise creation is rejected. An explicit
  product contradicting a resolved reference is rejected.
- **P3.2:** inspection creation and finalization lock gate then ticket, then the
  inspection, and revalidate the actual finalized ticket: status finalized,
  not voided, active loaded/empty event pair matching committed canonical weights,
  positive `net_load_weight`, unit `KG`, org/branch consistency. Door
  departure after finalization does not invalidate the measurement; ticket
  voiding does. P3.2 lock order is extended, not rewritten.
- **P3.4 receiving contract:** consume only `finalized` inspection decisions with
  authoritative `accepted` or explicitly approved `conditionally_accepted`
  outcome, and recheck current ticket status/non-void/active evidence before
  creating a receipt. Store exact inspection/evaluation/decision/ticket ids;
  carry physical net load, quality-adjusted commercial quantity, deduction
  breakdown, spec/policy versions, decision status/time, supplier/product/
  contract/PO/org/branch snapshots. Reject rejected, incomplete, voided,
  superseded, stale, or non-authoritative decisions; prevent duplicate
  consumption; treat later ticket voiding or decision supersession as
  invalidation evidence (never silently rewrite history). P3.4 must implement
  the receiving transaction; P3.3 creates no receipt/inventory row.
- **P3.5 settlement:** quality-adjusted quantity is not final payable quantity;
  P3.5 owns reconciliation, additional commercial adjustments, and settlement
  preparation. P3.3 creates no supplier payable or accounting posting.

## Concurrency, transaction boundaries, and idempotency

- Lock order: `org FOR SHARE` (active-organization check) -> `gate_entry FOR
  UPDATE` -> `weighbridge_ticket FOR UPDATE` -> `quality_inspection FOR UPDATE`
  -> specification/policy locks (`FOR SHARE` for spec approval/evaluation,
  policy `FOR UPDATE` for retirement). No automatic retries.
- Inspection-targeted mutations serialize against ticket voiding and each other.
  P3.2 ticket void locks gate then ticket; finalization/evaluation revalidate
  ticket eligibility after acquiring locks, so a decision cannot silently become
  valid for a ticket voided before commit. If ticket voiding commits after a
  decision, live eligibility checks exclude it while history stays readable.
- Finalization is atomic: lock inspection, revalidate lifecycle and ticket,
  re-resolve observations, recompute/verify the evaluation against current
  inputs/lines (mismatch -> `procurement.evaluation_stale`), validate decision
  and override rules, persist decision and inspection status, stage audit and
  idempotency, commit. Failure rolls back all effects.
- Observation corrections lock the inspection; a concurrent evaluation either
  uses the consistent corrected set or the correction invalidates the current
  evaluation pointer, requiring re-evaluation before finalization.
- Policy retirement is coordinated with specification approval/evaluation using
  policy row locks and the non-retired-reference check; retiring a policy
  cannot race out from under a newly approved specification.
- Idempotency keys are supported for inspection create, sample/observation
  record and correction, evaluation, submit-review, finalization, reinspection,
  and voiding. Reusing a key with a different payload returns
  `409 procurement.idempotency_conflict`; a retry with the same key/payload
  returns the original resource without duplicating effects.
- PostgreSQL concurrency tests use independent sessions and barriers (inspection
  creation, correction, evaluation vs correction, finalization, void,
  finalization vs ticket void, reinspection, idempotency conflict, rollback,
  unique/FK integrity, decimal persistence).

## Permissions (12 new, org-scoped; registry total 119)

- `procurement:quality_specifications.read`
- `procurement:quality_specifications.manage`
- `procurement:quality_specifications.approve`
- `procurement:quality_inspections.read`
- `procurement:quality_inspections.create`
- `procurement:quality_inspections.record`
- `procurement:quality_inspections.evaluate`
- `procurement:quality_inspections.finalize`
- `procurement:quality_inspections.override`
- `procurement:quality_inspections.reinspect`
- `procurement:quality_inspections.void`
- `procurement:quality_operations.read`

Branch-level grant provisioning remains deferred (ADR-029 / D12 B3); document
branch consistency is enforced in every handler and composite FK.

## API usage (all under `/api/v1/procurement`, `org_id`, session + CSRF)

- Quality parameters: `POST/GET /quality-parameters`,
  `GET/PATCH /quality-parameters/{id}`.
- Deduction policies: `POST/GET /quality-deduction-policies`,
  `GET/PATCH /quality-deduction-policies/{id}`,
  `POST .../{id}/new-version`, `POST .../{id}/approve|activate`,
  `POST .../{id}/retire`.
- Specifications: `POST/GET /quality-specifications`,
  `GET/PATCH /quality-specifications/{id}`,
  `POST .../{id}/requirements`,
  `PATCH/DELETE .../{id}/requirements/{requirement_id}`,
  `POST .../{id}/new-version`, `POST .../{id}/approve|activate`,
  `POST .../{id}/retire`.
- Inspections: `POST/GET /quality-inspections`,
  `GET /quality-inspections/{id}`, `GET .../{id}/detail` (bounded samples and
  observations), `POST/GET .../{id}/samples`,
  `POST .../{id}/designated-sample`,
  `POST/GET .../{id}/observations`,
  `POST .../{id}/observations/{obs_id}/correct`, `POST .../{id}/evaluate`,
  `GET .../{id}/evaluation`, `GET .../{id}/evaluations`,
  `GET .../{id}/evaluations/{eval_id}`, `POST .../{id}/submit-review`,
  `POST .../{id}/finalize`, `GET .../{id}/decision`,
  `POST .../{id}/reinspect`, `POST .../{id}/void`.
- Operations: `GET /quality-operations/inspections?view=...` with views
  `awaiting_sampling`, `awaiting_evaluation`, `requires_review` (pending-review
  inspections plus finalized decisions with outcome `requires_review`),
  `finalized_accepted`, `rejected`, `requires_reinspection`,
  `eligible_for_receiving`; `GET /quality-operations/decisions` filtered by
  branch/supplier/product/outcome/date range.
- Request schemas reject unknown/protected fields (`extra=forbid`); all lists
  are bounded (`limit` <= 200) with deterministic ordering; observation history
  is never unbounded. Errors are RFC 9457 problem documents with
  `procurement.*` codes.

## Audit behavior

Every quality write and its audit event commit in the same transaction under
`CATEGORY_BUSINESS`, with actor, org, branch, resource id, action, outcome,
reason, and relevant version/reference metadata. Actions cover parameter
created/updated; specification/policy created/revised/approved/activated/
retired; inspection created/submitted_for_review/superseded/voided; sample
recorded/designated; observation recorded/corrected; reinspection requested;
evaluation generated; decision finalized/rejected; override authorized. As with
P3.2, pre-handler authentication/permission denials are handled by the platform
access-control path and are not P3.3 business-audit events.

## Worked numerical examples (illustrative test policies, not universal rules)

Example delivery: loaded 18,000 kg, empty 8,000 kg -> **physical net load
10,000 kg** (P3.2 evidence, unchanged by any P3.3 calculation).

| Scenario | Policy | Observed / reference | Deduction | Quality-adjusted commercial quantity |
|---|---|---|---|---|
| A | moisture direct | 14% / 14% | 0 kg | 10,000 kg |
| B | moisture direct | 18% / 14% | 10,000 x 4 / 100 = 400 kg | 9,600 kg |
| C | dry-matter equivalent | 18% / 14% | 10,000 - 10,000 x 82/86 = 465.116279069767 kg | 9,534.883720930233 kg |
| D independent | 4% + 2% impurity, original basis | 4%, 2% | 400 + 200 = 600 kg | 9,400 kg |
| D sequential | 4% then 2% on remaining | 4%, 2% | 400 + 192 = 592 kg | 9,408 kg |
| P | packaging tare | 200 packages x 0.05 kg | 10 kg | (with B) 9,590 kg |

These quantities are distinct: physical net load (P3.2), commercial deduction,
quality-adjusted commercial quantity (P3.3), future accepted/receipt quantity
(P3.4), and future final payable quantity (P3.5) are not interchangeable.
