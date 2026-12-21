# Procurement module (P3.1)

Commercial commitment layer for PackYoRiceBag: supplier procurement contracts
and purchase orders. **Not implemented here:** gate entry, weighbridge tickets,
quality inspection/deductions, physical purchase receipts, inventory movements,
lots, supplier payments, AP/GL postings, or tax. No received/accepted/payable
quantities exist in P3.1 (P3.2+ integration boundary only).

## Schema and tables (migration 0036, schema `procurement`)

- `procurement.contract` + `procurement.contract_line`: contract header and
  stable lines. Draft-only edits; approved documents are changed only via
  explicit amendments.
- `procurement.contract_revision`: immutable JSON snapshot per approved revision
  (header + lines + approval metadata) with amendment reason/actor/timestamp.
- `procurement.purchase_order` + `procurement.purchase_order_line`: standalone or
  contract-linked purchase orders; every line snapshots unit code/id/factor and
  price-basis unit code/id/factor. Header/line amounts are server calculated.
- `procurement.document_sequence`: atomic per-org/document-type/year counter used
  with `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`. Numbers are
  `PC-YYYY-NNNNNN` / `PO-YYYY-NNNNNN`; rollback returns the number; cancelled
  numbers are never reused. No MAX(number)+1.
- `procurement.idempotency_record`: unique `(organization_id, operation,
  idempotency_key)` with SHA-256 request hash for create-command replay.

All tables use org-scoped composite FKs; a child cannot point at a parent in
another organization. `branch_id` is required and validated against the active
organization branch. Permissions are organization-scoped in P3.1 (ADR-029 branch
grant provisioning remains deferred; same boundary as org warehouses in D12 B3).

## Lifecycle state machines

Contract statuses: `draft -> pending_approval -> approved -> closed`;
`draft`/`pending_approval`/`approved` may transition to `cancelled` (approved
cannot be cancelled while active purchase orders consume allocation). Only
`draft` headers/lines are directly editable. Approved contracts can be explicitly
amended (permission `procurement:contracts.amend`) with a non-empty reason:
header dates/terms/notes and line quantity/price/basis/tolerance/window/notes may
change; supplier/product/currency/units are fixed at approval. Each approval/
amendment writes a new revision snapshot. An amendment that would reduce any
contract line below its currently allocated quantity is rejected; existing
purchase orders are never altered.

Purchase order statuses: `draft -> pending_approval -> approved -> issued`;
any non-cancelled state may transition to `cancelled`. Only draft headers/lines
are editable. `approved` and `issued` consume contract allocation; drafts and
pending orders reserve nothing. Cancellation changes status (releasing allocation
because allocation is derived from live rows) and preserves the order/audit.

Repeated submit/approve/issue/cancel/close requests are idempotent no-ops with
no duplicate audit event. Delete endpoints exist only for draft lines; approved
documents are never deleted.

## Permissions (15, seeded by migration 0036)

`procurement:contracts.{read,create,update,submit,approve,amend,cancel,close}`
and `procurement:purchase_orders.{read,create,update,submit,approve,issue,cancel}`.
All are non-platform and therefore attached to `org_admin` by bootstrap. Create
and approve are distinct capabilities; the same identity holding both may create
and approve (no separate actor rule exists in P1.2; documented limitation).

## Calculations, units, and historical stability

- Quantities `NUMERIC(18,3)`, unit prices `NUMERIC(18,6)`, money `NUMERIC(18,2)`.
- Binary floats and booleans are rejected for decimal fields. Decimal context 28,
  no intermediate quantization; one final money quantize to 2dp `ROUND_HALF_EVEN`.
- Line amount = `(quantity converted to price-basis unit) / price_basis_quantity
  * unit_price`. Trace (pre-round values, factors, mode/scale) is stored on each
  line in `calculation_trace`; client-supplied totals are never accepted.
- Units must be active and share a measurement dimension. Conversion uses the
  universal `factor_to_canonical` snapshot (`NUMERIC(24,12)`), so later master
  data changes cannot alter historical amounts or allocations. Product-specific
  packaging bridge conversions are not applied automatically in P3.1.
- A contract line snapshots `unit_code`/`factor` and price-basis unit code/factor;
  purchase-order lines snapshot their own basis. Allocation converts each
  consuming PO line to the contract line unit using the snapshotted factors.

## Contract allocation (concurrency-safe)

Single authoritative mechanism: allocation is derived from live PO lines whose
order status is `approved` or `issued`. No mutable counter exists. Approval/cancel
and contract amendment acquire a transaction-scoped advisory lock keyed by the
contract id, then lock the contract row `FOR UPDATE`, and re-check in the same
transaction. Over-allocation returns `409 procurement.insufficient_allocation`.
`quantity_tolerance_percent` (0-100) is the only explicit tolerance; null/0 means
none. Cancellation releases allocation by no longer matching consuming statuses.

## Eligibility and historical reads

Creating/submitting/approving a new commitment requires an active organization,
active branch in the org, active supplier party with active `supplier` role,
active `goods` product (optional active variant), and active compatible units.
After approval/deactivation, historical documents remain readable with their
snapshots. New purchase orders against an approved contract are refused if the
supplier/product/branch/contract is inactive or the order date is outside the
contract effective/expiry window (contract status must be `approved` and
supplier/branch/currency must match).

## API (prefix `/api/v1/procurement`, `org_id` query param + session cookie/CSRF)

Contracts: `POST /contracts`, `GET /contracts` (filters supplier/status/number/
branch/product/date range; deterministic ordering; limit/offset), `GET
/contracts/{id}` (includes lines with live allocated/remaining qty), `PATCH
/contracts/{id}`, `POST/PATCH/DELETE /contracts/{id}/lines[/line_id]`, `POST
/contracts/{id}/{submit,approve,amend,cancel,close}`. Optional `expected_version`
guards edits (409 `procurement.version_conflict`). `Idempotency-Key` on create
replays the same payload and rejects differing payloads with 409.

Purchase orders: `POST/GET /purchase-orders`, `GET/PATCH /purchase-orders/{id}`,
`POST/PATCH/DELETE /purchase-orders/{id}/lines[/line_id]`, `POST
/purchase-orders/{id}/{submit,approve,issue,cancel}`.

Errors are RFC 9457 problem documents with `procurement.*` codes (404 missing/
foreign, 422 invalid/eligibility/unit, 409 transition/allocation/version/duplicate/
idempotency/contract-in-use). Audit events use the central catalogue under
`CATEGORY_BUSINESS`: contract created/updated/submitted/approved/amended/cancelled/
closed, purchase order created/updated/submitted/approved/issued/cancelled, and
allocation changed. Every write and its audit event commit atomically.

## P3.2 integration boundary

Future intake/weighbridge operations may reference stable IDs on organization,
branch, supplier party, contract, contract line, purchase order, purchase order
line, product/variant, unit snapshots, expected quantities, delivery windows, and
commercial terms. P3.1 deliberately stores no receipt, weighbridge, received,
accepted, or payable quantity/state; ordered quantities are commercial commitments
only and must never be treated as physically received.
