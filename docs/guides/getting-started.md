# Getting Started, Termux

This guide matches the current repository: platform kernel plus the iam, org,
fiscal and config modules. See docs/project/STATUS.md for the living state.

## Prerequisites

- Termux with python 3.12 to 3.15. This device reports 3.14.10.
- PostgreSQL 17 required by P0.3 ADR-DB-001. Not installed on this device yet.
- libpq, provided by the postgresql package, for the pure-Python psycopg driver.

## 1. Create and activate a virtual environment

    cd /storage/emulated/0/projects/pyrb
    python -m venv .venv
    source .venv/bin/activate

## 2. Install backend and dev dependencies

    python -m pip install --upgrade pip
    python -m pip install -e ./backend[dev]

If pydantic-core fails to build, install Rust first:

    pkg install rust binutils

Then rerun the install. No Rust is currently installed on this device.

## 3. Configure environment

    cp backend/.env.example backend/.env

Edit backend/.env and set a real local password in PYRB_DATABASE__URL.
Never commit backend/.env.

## 4. Install and start PostgreSQL, when ready

    bash scripts/dev-termux-setup.sh

This installs PostgreSQL, initializes a cluster, and creates pyrb and pyrb_test.
It warns if the major version is not 17.

## 5. Run the application

    cd backend
    python -m uvicorn pyrb.main:create_app --factory --host 127.0.0.1 --port 8000

Health endpoints:

- GET /healthz, liveness, never needs the database
- GET /readyz, readiness, needs a live PostgreSQL, returns 503 problem+json otherwise

### Production deployment contract (P11C-11)

The login request rate limiter (`TokenBucket`) is in-process. The chosen
deployment model is a **single uvicorn worker on one host behind the trusted
Caddy reverse proxy**, not shared limiter storage:

- Run exactly one worker process (no `--workers` greater than 1, no multiple
  app replicas). Multiple workers multiply the effective login rate limit.
- Keep the app private: for a host process bind loopback (`--host 127.0.0.1`);
  in the Compose stack port 8000 is not published to the host, the app listens
  only on the private bridge network, and only Caddy's fixed IP is trusted.
  Never publish or expose port 8000 directly.
- Enable proxy headers and trust only the proxy address, for example:

      python -m uvicorn pyrb.main:create_app --factory \
        --host 127.0.0.1 --port 8000 --workers 1 \
        --proxy-headers --forwarded-allow-ips 127.0.0.1

  Caddy is the sole ingress. Configure it so client-supplied forwarding
  headers from untrusted upstreams are ignored/overwritten (do not add
  untrusted `trusted_proxies`). Before go-live, verify the application sees
  the real client IP, not the proxy address or a spoofed value.
- Failed-login lockout state is DB-backed (`iam.login_throttle`, migration
  0034) and shared across database connections; only the login request token
  bucket is per-worker.
- Scaling beyond one worker or replica requires shared limiter storage and an
  Accepted ADR before it is enabled. Shared storage was not chosen now because
  the deployment target is a single host, ADR-010 accepts an in-process limiter
  initially, and adding Redis or another shared store would introduce new
  infrastructure/dependency outside this workstream.

Live deployment verification is **D11 VERIFIED (2026-12-30) — deployment
artifacts complete; the Render frontend
(`https://pyrb-web.onrender.com`) returned `http_status=413
host=pyrb-web.onrender.com loopback=False` with `INGRESS_VERIFIED` (exit 0) and
no application problem code**. The Compose stack
(`Dockerfile`, `docker-compose.yml`, `deploy/Caddyfile`, `.env.example`,
`pyrb.worker`) and the exact operator ingress-verification sequence are in
`docs/guides/deployment.md`. Deployment artifacts and static tests do not close
D11; only `scripts/verify_ingress_limit.py` exiting 0 against the deployed
public HTTPS endpoint does.

## 6. Run tests

No database needed for the fast subset:

    bash scripts/test.sh "unit or architecture"

Full local subset, needs dependencies installed, DB tests still require PostgreSQL:

    bash scripts/check.sh

Database tests, require PostgreSQL and PYRB_TEST_DATABASE__URL:

    export PYRB_TEST_DATABASE__URL="postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb_test"
    bash scripts/test.sh "integration"

## 7. Quality checks

bash scripts/check.sh runs format, lint, types, and the local test subset.
It prints which mandatory categories were not run locally, such as concurrency, E2E, perf, and scans.
CI is authoritative, see .github/workflows/ci.yml.

## Common problems

- requires a different Python: resolved by ADR-017, range widened below 3.15
- psycopg cannot find libpq: install the postgresql package, it provides libpq
- pydantic-core build failure: install Rust with pkg install rust binutils
- PEP 668 externally-managed-environment: always use the venv from step 1
- /readyz returns 503: PostgreSQL is not running or not reachable, that is correct behavior

## Fresh installation (Batch E)

A fresh database has no organization and no administrator. Create both in ONE
transaction with the operator-run bootstrap:

```bash
cd backend
export PYRB_DATABASE__URL='postgresql+psycopg://pyrb:CHANGE_ME@127.0.0.1:5432/pyrb'
python -m alembic upgrade head
python -m pyrb.modules.iam.bootstrap \
  --login owner@example.com --name Owner \
  --org-code MILL01 --org-name 'My Mill'
```

This creates the organization, the org_admin role, the platform_admin role, the
user, the membership and both grants atomically. Installation is ONE-TIME (P1R-2, migration 0024). Re-running with the SAME
login and org code is a strict no-op ("already installed"); any other login
is refused and can never create another privileged identity. It is never
auto-executed and never overwrites a password.

Break-glass / adding a platform administrator AFTER installation (trusted
operator act, audited, ADR-027):
```bash
python -m pyrb.modules.iam.bootstrap --org-id <ORG_UUID> --platform-admin \
  --confirm-platform-admin-extension --login newadmin@example.com --name "New Admin"
```
After upgrading an existing deployment to 0024, re-run
`python scripts/provision_ci_roles.py` as the owner so the runtime role can
read/insert iam.installation_state.

Additional organizations are provisioned by a platform administrator through
POST /api/v1/org/platform/organizations, which also creates the initial admin
in the same transaction.

## Runtime database privileges (Batch J)

The application must NOT run as a superuser and must NOT own audit.event.
After migrating, provision the runtime roles as the owner. The script requires
operator-provided passwords in `PYRB_APP_PASSWORD` and `PYRB_REPORT_PASSWORD`;
missing, default, short (<16 chars), or duplicate passwords are refused and
passwords are never printed:

```bash
export PYRB_APP_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')"
export PYRB_REPORT_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')"
python scripts/provision_ci_roles.py      # CI
psql -v runtime_role=pyrb_app -f scripts/provision-audit-privileges.sql
```

`pyrb_app` receives explicit per-table runtime grants (append-only on
`audit.event`, reads on the permission catalogue, and no blanket DELETE), plus
`ALTER DEFAULT PRIVILEGES` for future module tables. `pyrb_report` is read-only
with column-scoped grants that exclude password hashes, session credentials and
sensitive audit columns. Keep the password environment variables exported for
any re-run after later upgrades.

Triggers are defense in depth; privileges are the primary guarantee.

## Timezone data

`tzdata` is a declared dependency. Without it, IANA timezone validation cannot
run on platforms that ship no system zone database (including Termux).

## Parties (P2.1)
After `python -m alembic upgrade head` (head 0025), on EXISTING deployments:
1. Re-run `python scripts/provision_ci_roles.py` as the owner (mdm grants).
2. Attach the new mdm:* capabilities to org_admin by re-running the bootstrap
   (never overwrites a password):
   `python -m pyrb.modules.iam.bootstrap --org-id <ORG_UUID> --login <existing-admin> --name <name>`
Party APIs live under /api/v1/mdm/parties (org_id query param, session cookie +
CSRF header). Business roles (farmer/supplier/...) are NOT authorization roles.

## Products (P2.2)
After `python -m alembic upgrade head` (head 0026), on EXISTING deployments re-run
the org-admin bootstrap so the 7 new mdm:product* capabilities attach to org_admin
(never overwrites a password):
`python -m pyrb.modules.iam.bootstrap --org-id <ORG_UUID> --login <existing-admin> --name <name>`
Product APIs live under /api/v1/mdm/products, /api/v1/mdm/product-categories and
/api/v1/mdm/product-attributes (org_id query param, session cookie + CSRF header).
Product categories and attribute definitions are NOT authorization roles.
Units of measurement are NOT part of P2.2; P2.3 will add them.

## Units of measurement (P2.3)
After `python -m alembic upgrade head` (head 0027), on EXISTING deployments:
1. Re-run `python scripts/provision_ci_roles.py` as owner.
2. Re-run the org-admin bootstrap (attaches the 4 new mdm unit capabilities).
3. As an org admin, call `POST /api/v1/mdm/units/provision-standard?org_id=...`
   to materialize the SI catalogue (idempotent).
4. Define commercial units explicitly, e.g. MAUND with the organization's
   chosen kilogram factor. The system never assumes a maund mass.
Conversions: `GET /api/v1/mdm/conversions?org_id=...&source_unit_id=...&
target_unit_id=...&quantity=...` (Decimal string quantities recommended).

## Storage locations (P2.4)
After `python -m alembic upgrade head` (head 0028), on EXISTING deployments:
1. Re-run `python scripts/provision_ci_roles.py` as owner.
2. Re-run the org-admin bootstrap (attaches the 5 new org:locations.* codes).
Warehouse CRUD is unchanged: keep using the P1.3 org warehouse endpoints.
Locations: `POST /api/v1/org/warehouses/{warehouse_id}/locations`,
`GET /api/v1/org/locations/{id}`, `.../ancestors`, `.../subtree`,
`POST /api/v1/org/locations/{id}/reparent|deactivate|activate`.
A storage location records WHERE material physically is. It never records
quantity, ownership, reservation, valuation or production stage.

## Master-data import (P2.5)
After `python -m alembic upgrade head` (head 0029), on EXISTING deployments re-run
`python scripts/provision_ci_roles.py` and the org-admin bootstrap (6 new codes).

Workflow (one entity type per job, in dependency order):
1. `GET /api/v1/mdm/import-templates` — real field names and limits.
2. `POST /api/v1/mdm/imports?org_id=..&entity_type=unit&file_name=units.csv`
   with a raw `text/csv` body (NOT multipart).
3. `POST /api/v1/mdm/imports/{id}/preview` — validates; creates NO master data.
4. `GET /api/v1/mdm/imports/{id}/rows` — fix every blocking row.
5. `POST /api/v1/mdm/imports/{id}/approve` then `.../execute`.

Order: unit, product_category, product_attribute, party, product, product_unit,
product_conversion. Within a file, order rows parents-first. Party imports REQUIRE
external_ref (the idempotency key). Re-running is safe: existing records are
reported as already_exists, never duplicated.

Configure a hard request-body limit in the reverse proxy (Caddy) as defence in
depth; the application cap is 1 MiB.

Import authorization (P2.5): executing an import requires the target entity's
create capability IN ADDITION to mdm:imports.execute — e.g. a unit import also
needs mdm:units.manage, a product import also needs mdm:products.create. Preview
enforces the same requirement, so it will not approve work you cannot perform.

## Payload retention and abandonment expiration (P2R-25 / D10)
Terminal import rows (created / already_exists / blocked) have their raw payload
cleared automatically. Retryable rows (pending / failed) in terminal jobs keep
their payload until an operator purges them with an EXPLICIT window; there is no
default in code (D1: 30 days, run daily).

D10 abandonment expiration is implemented with the owner-approved fixed 90-day
window. An `uploaded` or `preview_ready` import job whose last job update is
older than 90 days transitions to the terminal `expired` state; payload bytes
are removed, pending rows become `failed` with `mdm.import_payload_expired`, and
the job, row, and audit history are preserved. Expired jobs cannot be previewed,
approved, or executed. `approved` and `processing` jobs are never expired, and a
concurrent approval/preview that wins the parent-job lock causes expiration to
skip the job.

The same daily call runs D1 payload purging and D10 expiration:

    PYRB_BASE_URL=https://erp.example.com PYRB_LOGIN=... PYRB_PASSWORD=... \
      python scripts/purge_import_payloads.py --org-id UUID --older-than-days 30

An expired pending row becomes failed with mdm.import_payload_expired; re-upload
the file to retry it.

## Verifying the ingress body limit (F6)
The application middleware caps bodies at 1 MiB, but the ingress limit is the
outer defence and is required in production.

    python scripts/verify_ingress_limit.py --base-url https://erp.example.com

PASS with HTTP 413 means the ingress rejected it without an application problem
code. HTTP 413 (or legacy HTTP 422) with platform.request_body_too_large means
only the application layer fired: configure the ingress and re-run. Anything
else is a FAIL.

## Procurement contracts and purchase orders (P3.1)

Migration 0036 adds the `procurement` schema and seeds 15 organization-scoped
capabilities (`procurement:contracts.*`, `procurement:purchase_orders.*`). After
`python -m alembic upgrade head`, re-run `python scripts/provision_ci_roles.py`
as owner and re-run the org-admin bootstrap so org_admin attaches the new
capabilities. All `/api/v1/procurement` routes use `org_id`, session cookie +
CSRF, and branch_id validated inside the organization.

Workflow:
1. `POST /api/v1/procurement/contracts` creates a draft (`PC-YYYY-NNNNNN`).
   Optional `Idempotency-Key` replays same-payload creation; unique
   `external_ref` per organization rejects duplicates.
2. `POST /contracts/{id}/lines` adds lines. Provide product (goods), quantity +
   UoM, price + price-basis quantity/UoM. Decimal inputs are strings/decimals,
   never binary floats; line amounts and totals are server-computed with
   Decimal context 28 and final `ROUND_HALF_EVEN` to 2dp. Unit codes and
   `factor_to_canonical` are snapshotted on each line.
3. `POST /contracts/{id}/submit` then `.../approve`. Approved contracts are
   read-only; `.../amend` with a reason changes allowed header terms/dates and
   line quantity/price/tolerance/window/notes, writes a new immutable
   `contract_revision` snapshot, and rejects reductions below consumed
   allocation. `.../cancel` and `.../close` are explicit terminal transitions.
4. `POST /api/v1/procurement/purchase-orders` creates standalone or
   contract-linked orders (`PO-YYYY-NNNNNN`); linked orders must match the
   contract's supplier/branch/currency and order date window, and linked lines
   must reference compatible contract lines. `.../submit`, `.../approve`,
   `.../issue`, `.../cancel`.
5. Only `approved`/`issued` purchase orders consume contract allocation;
   drafts do not reserve quantity. Allocation is derived from live rows under a
   contract advisory lock + row lock, so concurrent approvals cannot exceed the
   contract line quantity (plus optional approved `quantity_tolerance_percent`).
   Cancellation releases allocation; history is preserved.

Contracts/POs are commercial commitments only: no gate entry, weighbridge,
quality deductions, physical receipts, inventory, or accounting postings are
created. See `backend/src/pyrb/modules/procurement/README.md` for the full
domain/lifecycle/allocation/API contract and P3.2 integration boundary.

## Gate entry and weighbridge operations (P3.2)

Migration 0037 adds the `weighbridge_station`, `gate_entry`, `weighbridge_ticket`,
and `weighment_event` tables to the `procurement` schema and seeds 12
organization-scoped capabilities (`procurement:gate_entries.*`,
`procurement:weighbridge_stations.*`, `procurement:weighbridge_tickets.*`,
`procurement:operations.read`). After `python -m alembic upgrade head`, re-run
`python scripts/provision_ci_roles.py` as owner and re-run the org-admin bootstrap
so org_admin attaches the new capabilities. All `/api/v1/procurement` routes use
`org_id`, session cookie + CSRF, and branch_id validated inside the organization.

Workflow:
1. `POST /api/v1/procurement/weighbridge-stations` creates a station
   (`branch_id`, `code`, `name`); `PATCH` updates the name only;
   `POST .../{id}/activate|deactivate` toggles `is_active`. Deactivation never
   rewrites historical tickets.
2. `POST /api/v1/procurement/gate-entries` registers a visit
   (`GE-YYYY-NNNNNN`) with vehicle registration (display + normalized), optional
   vehicle type/trailer/transporter, and optional procurement references
   (supplier, contract, PO, PO line, expected product/variant). References are
   validated for org, branch, supplier consistency, contract↔PO consistency, and
   product↔PO/line consistency. An active vehicle may have only one non-departed,
   non-cancelled visit per branch. `PATCH` edits identity/references before
   weighing starts; `POST .../depart` records departure; `POST .../cancel`
   cancels an unweighed visit.
3. `POST /api/v1/procurement/tickets` creates a ticket (`WT-YYYY-NNNNNN`) bound
   to one gate entry and one active station in the same branch; one non-voided
   ticket per gate entry. `POST .../measurements` records a loaded or empty
   weighment event with a decimal-string weight, unit id, and measured-at; the
   unit's factor is snapshotted and the canonical KG weight is computed at scale
   12. `POST .../reweigh` supersedes the active measurement for a role with a
   reason, preserving the original. `POST .../finalize` requires one active
   loaded and one active empty measurement, rejects `loaded <= empty`, computes
   `net_load = loaded_canonical − empty_canonical`, and locks the ticket.
   `POST .../void` voids a ticket with a reason, preserving its measurements.
4. Physical net load is a weighing fact only: it is not quality acceptance,
   payable quantity, or inventory ownership. No quality deductions, receipts,
   inventory movements, lots, payments, AP/GL, tax, or hardware integration exist
   in P3.2; those belong to P3.3/P3.4.

Operational queries and policies:
- `GET /gate-entries/incomplete` lists departed/cancelled visits with no
  finalized ticket. Gate/ticket lists accept repeated `statuses` (for example
  `?statuses=registered&statuses=weighing`) for on-site/awaiting views.
- Measurement history (`GET /tickets/{id}/measurements`, `.../detail`) is
  bounded with `limit`/`offset` (max 200); it is never returned unbounded.
- `measured_at` is actual measurement time (not the audit clock) and must be at
  or after gate arrival (60s skew tolerance) and not in the future; a reweigh
  may not precede the measurement it supersedes. Voiding a ticket deactivates
  its measurements while preserving history. `GET /tickets/{id}/replacement`
  returns a replacement ticket for a source ticket.
- One ticket is bound to one station; cross-station first/second weighing is not
  supported in P3.2. Vehicle identity is locked once weighing starts.

Permissions: `gate_entries.{read,register,depart}`,
`weighbridge_stations.{read,manage}`, `weighbridge_tickets.{read,create,weigh,
reweigh,finalize,void}`, and `operations.read` are all organization-scoped and
attached to org_admin by bootstrap. Every write and its audit event commit
atomically under `CATEGORY_BUSINESS`.

## Quality inspection and procurement deductions (P3.3)

Migrations 0038-0040 add quality parameters, versioned specifications, versioned
deduction policies, inspections, samples, observations, evaluations, deduction
lines, and decisions to schema `procurement`; add designation-reason provenance
and database immutability/append-only guards (0039); and align the active
inspection unique index with pre-finalization reinspection (0040). They seed 12
organization-scoped capabilities (`procurement:quality_specifications.*`,
`procurement:quality_inspections.*`, `procurement:quality_operations.read`).
After `python -m alembic upgrade head`, re-run `python scripts/provision_ci_roles.py`
as owner and re-run the org-admin bootstrap so new capabilities attach to
org_admin.

Workflow:
1. Create percentage parameter definitions (`POST /quality-parameters`); values
   are percentage points (18 = 18%, never a fraction).
2. Create draft deduction policies (`POST /quality-deduction-policies`),
   approve, then activate. Supported explicit types: `no_deduction`,
   `moisture_direct_percentage_point`, `dry_matter_equivalent`,
   `impurity_percentage`, `fixed_mass_deduction`, `packaging_tare`. No arbitrary
   formulas; no universal moisture/katoti threshold is hardcoded.
3. Create a draft specification (`POST /quality-specifications`) with ordered
   requirements/thresholds referencing active policies, approve, then activate.
   Approved/active versions are immutable; use `.../new-version` to revise.
   Contract deliveries require a contract-specific active specification; no
   default is silently substituted.
4. Create an inspection (`POST /quality-inspections`) against a finalized,
   non-voided weighbridge ticket. The inspection snapshots supplier/product/
   contract/PO references from the gate entry and pins a specification version.
   Add samples and observations; a designated sample resolves multiple samples
   without automatic averaging. Corrections supersede active observations with a
   reason and preserve history.
5. Request evaluation (`POST .../{id}/evaluate`). Missing required observations
   reject evaluation; deductions use exact Decimal arithmetic and are persisted
   with unrounded/rounded lines and full inputs/specification snapshots.
6. Finalize a decision (`POST .../{id}/finalize`) with outcome `accepted`,
   `conditionally_accepted`, `rejected`, or `requires_review`. Outcomes that
   differ from the calculated recommendation, mandatory-rejection overrides, and
   conditional acceptance require `quality_inspections.override` plus a documented
   reason; the original recommendation is preserved.
7. Request reinspection (`POST .../{id}/reinspect`) to create a replacement
   inspection referencing the original; the original and decision remain
   readable, the previous decision becomes non-authoritative, and only one
   authoritative decision per ticket exists. Voiding preserves history too.

Physical net load remains P3.2 evidence and is never overwritten. A finalized
quality decision is acceptance evidence only: P3.3 creates no purchase receipt,
inventory movement, lot, supplier payable, settlement, or journal posting.
P3.4 eligibility requires a finalized authoritative `accepted` or approved
`conditionally_accepted` decision and a still-finalized (non-voided) ticket.
Operational views are available at `GET /quality-operations/inspections?view=...`
(awaiting sampling/evaluation, requires review, accepted, rejected, requiring
reinspection, eligible for receiving) and `GET /quality-operations/decisions`.
Observation history and detail endpoints are bounded (`limit` <= 200).

Permissions: `quality_specifications.{read,manage,approve}`,
`quality_inspections.{read,create,record,evaluate,finalize,override,reinspect,
void}`, and `quality_operations.read`. Every write and audit event commit
atomically with branch attribution.

## Pool capacity for imports (P2RES §10)
Import execution holds TWO connections: the work Session keeps one after
organization authorization, and the advisory lock owns a dedicated physical
connection. Size the pool as `2 x concurrent_imports + ordinary traffic`.
`pool_size=1, max_overflow=0` is unsupported and fails with a controlled
SQLAlchemy pool timeout, never an indefinite hang.

## Retention operations (D1/D2/D3/D10)
Recommended: purge daily with `--older-than-days 30`, using an account that
holds `mdm:imports.retention.manage` (org_admin by default). This runs D1 on
retryable rows in terminal jobs and D10 on `uploaded`/`preview_ready` jobs idle
past 90 days. `approved` and `processing` jobs are never purged or expired.
Expired retryable rows become `failed` with `mdm.import_payload_expired`;
re-upload the file to retry them.

## Retention scheduling (F09)
Run daily, off-peak, as an account holding `mdm:imports.retention.manage`
(org_admin by default). The same scheduled call covers both the 30-day D1
payload purge and the fixed 90-day D10 abandonment expiration. Example cron:

    15 3 * * * cd /srv/pyrb && PYRB_BASE_URL=https://erp.example.com \
      PYRB_LOGIN=... PYRB_PASSWORD=... \
      python scripts/purge_import_payloads.py --org-id UUID --older-than-days 30

Output is a single structured line, counters only, never payload content:

    purge_ok older_than_days=30 abandonment_window_days=90 purged=4 jobs_examined=6 jobs_skipped=2 jobs_affected=3 abandoned_jobs_examined=2 abandoned_jobs_skipped=0 abandoned_jobs_expired=1 abandoned_rows_cleared=7

Exit 0 = success (including a legitimate zero-deletion/zero-expiration run).
Exit 1 = failure; `purge_failed http_status=...` is written to stderr. Re-running
is always safe. A successful run emits `mdm.import.payloads_purged` when rows
were purged and one `mdm.import.expired` audit event per expired job in the same
transaction; a zero-mutation run emits none.


## Paddy receiving and purchase receipts (P3.4)

Migrations 0041-0043 add the minimal approved inventory receiving subset
(`inventory.lot`, `inventory.stock_transaction`, `inventory.stock_movement`,
`inventory.stock_balance`) and `procurement.purchase_receipt`, extend
`document_sequence` with `purchase_receipt` (`PR-YYYY-NNNNNN`), seed 6
organization-scoped capabilities (`procurement:purchase_receipts.{read,create,
update,post,cancel,reverse}`; registry total 125), enforce one active receipt
per gate entry (0042), and add destination/branch and owner/custody database
guards (0043). After
`python -m alembic upgrade head`, re-run the least-privilege role provisioning
and org-admin bootstrap so the runtime role and org_admin attach the new
inventory/receipt capabilities.

1. Create an active warehouse and an active leaf storage location (purpose
   `receiving`, `storage`, `staging`, or `other`) for the delivery branch.
2. Complete the P3.1 contract/PO commitment, P3.2 gate/ticket/weighbridge
   finalization, and P3.3 quality inspection/finalized accepted (or explicitly
   approved conditionally accepted) decision.
3. `POST /api/v1/procurement/purchase-receipts` with `quality_inspection_id`,
   explicit `warehouse_id` and `location_id` (plus optional `receipt_date` and
   `notes`) creates a draft (`PR-...`). Drafts do not create inventory or consume
   procurement quantity.
4. `PATCH /api/v1/procurement/purchase-receipts/{id}` updates only draft
   destination/date/notes; `POST .../{id}/cancel` cancels a draft with a reason.
5. `POST /api/v1/procurement/purchase-receipts/{id}/post` revalidates all
   upstream evidence and quantities, creates one lot (`LOT-PR-...`), stock
   transaction/movement, and balance atomically, and posts the physical net load
   in canonical KG. `quality_adjusted_quantity` and the pinned P3.3
   policy/deduction snapshot are preserved separately; commercial deductions do
   not reduce physical inventory.
6. `POST /api/v1/procurement/purchase-receipts/{id}/reverse` creates a
   compensating negative inventory movement with a required reason and preserves
   the original receipt/lot/movement history. Reversal is refused if stock is
   unavailable or reserved.
7. `GET /api/v1/procurement/purchase-receipts` and `.../{id}` provide bounded
   filtered receipt queries (including lot/inventory movement/transaction
   reverse filters) and traceability links: detail includes `lot_code`,
   `inventory_movements`, and computed source-evidence validity fields.
   Contract/PO line responses expose `received_quantity_kg` and
   `remaining_receivable_quantity_kg` computed from posted receipts.
   Posted receipts block PO/contract cancellation until reversed.

P3.4 stops at receiving: no P3.5 settlement, supplier payment, AP/GL, tax,
inventory issue/transfer/reservation, production, or sales is implemented.
See `backend/src/pyrb/modules/procurement/README.md` and
`backend/src/pyrb/modules/inventory/README.md` for full contracts.


## Procurement reconciliation and settlement preparation (P3.5)

Migrations 0044-0048 add `procurement.reconciliation` (one scope per PO or
direct contract), immutable `reconciliation_calculation`/`line`/`receipt`/
`adjustment` snapshots, `reconciliation_discrepancy` workflow, and
`settlement_preparation` (`SP-YYYY-NNNNNN`); 0045 splits live/approved scope
uniqueness; 0046 enforces upstream-correction resolution; 0047 adds DB
consistency guards + typed discrepancy values; 0048 removes the unsupported
currency-mismatch category. It seeds 10 organization-scoped capabilities
(`procurement:reconciliations.{read,create,calculate,resolve_discrepancy,approve,
cancel,supersede}`, `procurement:settlement_preparations.{read,prepare,cancel}`;
registry total 135).

1. Post eligible P3.4 purchase receipts for the commitment.
2. Create a draft reconciliation (`POST /api/v1/procurement/reconciliations`) for
   a purchase order or direct contract scope.
3. Calculate/recalculate (`POST .../reconciliations/{id}/calculate`): P3.5 reuses
   P3.1 price snapshots and the posted receipt's pinned P3.3 quality-adjusted
   quantity exactly once, preserves separate physical/inventory/commercial KG
   quantities, and records deterministic discrepancy rows.
4. Resolve open over-receipt/review discrepancies with reason/evidence
   (`POST .../discrepancies/{discrepancy_id}/resolve`) or correct upstream source
   evidence and recalculate. Upstream-evidence discrepancy types cannot be
   exception-resolved (`procurement.discrepancy_requires_upstream_correction`);
   recalculation and approval detect stale source fingerprints; immutable prior
   calculations remain retrievable and line breakdowns include discrepancy
   summaries.
5. Approve (`POST .../approve`) only when no blocking discrepancies are open and
   source evidence still matches the calculation.
6. Prepare an idempotent proposed settlement record
   (`POST .../reconciliations/{id}/settlement-preparations`). This is not a
   payment; statuses are `prepared`/`cancelled`, and cancellation requires a
   reason. Supplier summary (`GET /api/v1/procurement/suppliers/{id}/
   reconciliation-summary`) separates draft/approved/prepared amounts by
   currency, exposes direct source drill-down references, and reports actual
   payments as not implemented; contract summary (`GET /api/v1/procurement/
   contracts/{id}/reconciliation-summary`) provides contract-line quantity,
   discrepancy, and amount summaries. Approved-reconciliation breakdown is also
   readable with `settlement_preparations.read`. Tax handling is recorded as a
   future accounting/tax integration requirement; no tax is inferred.
