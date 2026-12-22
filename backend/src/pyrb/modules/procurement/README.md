# Procurement module (P3.1 + P3.2)

Commercial commitment layer (P3.1) plus the gate-entry and weighbridge
operations foundation (P3.2) for PackYoRiceBag at Pakistani rice mills.

P3.1 (migration 0036): supplier procurement contracts and purchase orders with
live allocation, snapshots, idempotency, and org-scoped permissions.

P3.2 (migration 0037): gate entries, weighbridge stations, weighbridge tickets,
individual loaded/empty weighment events, physical net load, controlled reweigh,
finalization, voiding, numbering, idempotency, concurrency, audit, permissions,
and bounded operational queries.

**Not implemented here:** quality inspection/deductions, purchase receipts,
inventory movements, lots, supplier payments, AP/GL postings, tax, hardware
integration (ANPR/RFID/GPS), workflow engines, fleet management, P3.3/P3.4.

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
ticket mutations on the gate-entry row lock.

### Weighment event (measurement)

- One row per actual recorded measurement; append-only.
- `sequence_no` per ticket; role `loaded` or `empty`; at most one active event
  per role per ticket (partial unique index).
- Original `weight_value` and snapshotted `unit_code_snapshot` /
  `unit_factor_snapshot` are preserved forever. Reweigh deactivates the prior
  event (`is_active = false`), links `supersedes_event_id`, records
  `reweigh_reason`, and inserts a new active event.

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

## Historical conversion strategy

The conversion basis (`unit_code_snapshot` + `unit_factor_snapshot`) is
snapshotted on every weighment event. A later change to unit configuration
cannot silently alter finalized historical tickets: canonical weight and net
load remain exactly as computed at measurement time.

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
level. Cross-organization retrieval of measurement history is not possible.

## Document numbering

- Gate entries: `GE-YYYY-NNNNNN`; weighbridge tickets: `WT-YYYY-NNNNNN`.
- Atomic per-org/document-type/year counter via `document_sequence`;
  concurrency-safe; rollback returns the number; cancelled numbers never reused.
- No `MAX(number)+1`.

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
- `GET /gate-entries` (list, filters branch/supplier/transporter/status/number/
  vehicle/contract/PO/arrival range), `GET /gate-entries/{id}`,
- `PATCH /gate-entries/{id}` (identity/references before weighing; `expected_version`),
- `POST /gate-entries/{id}/cancel` (reason; unweighed only),
- `POST /gate-entries/{id}/depart` (optional `Idempotency-Key`, `expected_version`),
- `GET /gate-entries/incomplete` (departed/cancelled visits without a finalized ticket;
  `operations.read`).

Tickets:
- `POST /tickets` (create, optional `Idempotency-Key`; `replaces_ticket_id` optional),
- `GET /tickets` (list with filters incl. status/finalized/voided ranges),
- `GET /tickets/{id}`, `GET /tickets/{id}/detail` (ticket + gate entry + measurements),
- `POST /tickets/{id}/measurements` (record; optional `Idempotency-Key`),
- `GET /tickets/{id}/measurements` (measurement history),
- `POST /tickets/{id}/reweigh` (controlled, reason; optional `Idempotency-Key`),
- `POST /tickets/{id}/finalize` (optional `Idempotency-Key`, `expected_version`),
- `POST /tickets/{id}/void` (reason; optional `Idempotency-Key`).

Decimal weights serialize as JSON strings; never binary floats. Protected fields
(ids, numbers, status, version, actors, timestamps) are absent from request
models: mass assignment is impossible by construction. Errors are RFC 9457
problem documents with `procurement.*` codes.

## Audit behavior

Every write and its audit event commit atomically under `CATEGORY_BUSINESS`.
Actions: gate_entry registered/updated/departed/cancelled,
weighbridge_station created/updated/activated/deactivated,
weighbridge_ticket created/finalized/voided/replacement_created,
weighment recorded/reweighed/superseded. Audit payloads carry document number,
status, ids, and changed fields — no unnecessary personal data.

## P3.3 and P3.4 integration boundaries

P3.2 owns physical weighing evidence only. Downstream consumers (quality
inspection, deductions, receipts, inventory, lots, payments, accounting) must
treat a finalized ticket's `net_load_weight` as a measurement fact, not as
quality acceptance or payable quantity. P3.3 will interpret quality (moisture,
impurities, specifications) and approved commercial deductions using finalized
P3.2 tickets as its measurement foundation, distinguishing physical net load
from quality-adjusted commercial quantities.

P3.2 deliberately provides no hook that auto-creates receipts, inventory
movements, or accounting postings from a finalized ticket.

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
