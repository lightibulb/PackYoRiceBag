# mdm module charter (P2.1)

Profile: lean (application + infrastructure + api; no domain layer, P0.2 D4).
Schema: `mdm`. Owns: Party, PartyRole, PartyContact, PartyAddress.
Depends on: iam facade (authorization + require_active_organization, which wraps
the org locking read — ADR-026/028 practice, same as fiscal/config).
Must never modify: any ledger, stock, money, iam/org/fiscal/config rows.

## Public interface (ADR-026 lazy facade)
- `get_party(session, party_id, org_id) -> PartyView | None`
- `has_active_role(session, org_id, party_id, role_code) -> bool`
- DTOs: PartyView, PartyRoleView, PartyContactView, PartyAddressView, DuplicateWarning
- `ROLE_CODES`; errors PartyNotFoundError, PartyInactiveError
- HTTP wiring: `pyrb.modules.mdm.api.router`

## Identity vs type vs roles vs status
Separate models. party_type (individual|organization) is IMMUTABLE (trigger).
Business roles are a controlled catalogue (customer, supplier, farmer, broker
[= arthi], transporter, service_provider) — NOT authorization roles. No `other`:
extension = code catalogue change + new migration. One row per (party, role)
ever; assign = create-or-reactivate; deactivate = soft stamp; full transition
history lives in the append-only audit trail.

## Lifecycle
Party active <-> inactive, idempotent (no-op => no audit). No delete path.
Deactivation does NOT cascade; effective usability = party active AND child
active. Reactivation preserves deactivated_at (history). Child mutations
require an ACTIVE party (mdm.party_inactive). ALL mdm writes require an active
organization (ADR-028; no exemption invented — deactivation is not security
revocation). Reads allowed on inactive orgs.

## Contacts / addresses
At most one primary ACTIVE child per party: partial unique index + CHECK,
maintained under the party row lock with demote -> FLUSH -> promote ordering
(SQLAlchemy emits INSERTs before UPDATEs; staging alone would violate the
partial unique index). First active child auto-primary; deactivating a primary
clears the flag; reactivation does not restore it; no auto-promotion.
Phone: E.164-shaped after separator removal (no country assumption, no new
dependency). Email: pragmatic structural check, not full RFC 5322. Country:
ISO-3166-1 alpha-2 FORMAT only; registry membership NOT claimed. No uniqueness
on names/phones/emails — duplicate detection is ADVISORY warnings only.
Hard uniqueness: external_ref per org (partial unique; P2.5 import key).

## Concurrency (ADR-009 pattern)
org.organization FOR SHARE -> mdm.party FOR UPDATE (populate_existing) ->
child FOR UPDATE. Single-table keyed locks; post-lock re-checks; one commit
per command; audit staged in the same transaction (recorder never flushes).

## Error codes
| Code | HTTP |
|---|---|
| mdm.party_not_found / mdm.party_role_not_found / mdm.party_contact_not_found / mdm.party_address_not_found | 404 |
| mdm.party_invalid / mdm.contact_invalid / mdm.address_invalid | 422 |
| mdm.role_invalid | 400 |
| mdm.party_conflict / mdm.role_conflict / mdm.party_inactive | 409 |

## Audit
14 `mdm.*` actions, category `business`. Contact/address metadata carries
field NAMES + ids + structural flags only — never phone/email/name/address
values. Reads unaudited (P1.4 policy). `"phone"` added to platform redaction
substrings as defense in depth.

## Known gaps (recorded)
Offset pagination + org-bounded ILIKE substring search (no pg_trgm; P21-09).
Last-writer-wins party updates under row lock (no If-Match; P21-10).
Command handlers return ORM rows; routes convert via queries (P15-12 debt).
Existing deployments must re-run role provisioning + org-admin bootstrap
(P21-07); migration grants nothing.

## P2.2 product catalogue

Owns additionally: ProductCategory, Product, ProductAttribute, ProductVariant,
ProductVariantAttribute (schema `mdm`, migration 0026).

### Identity is NOT operational state
`product_type` is `goods|service` ONLY. Raw / WIP / finished / reserved / damaged /
in-storage / sold / owned / consignment are NOT product states: process stage
belongs to production, condition/ownership/reservation to inventory, valuation to
costing (P0.1 D7). A product keeps its identity while its stock moves.

### Categories
Organization-scoped, single primary category per product (nullable so onboarding
is practical). Hierarchy: composite self-FK, cycle + self-parent + depth (>7
ancestors) rejected by `tg_product_category_guard`. Hierarchy mutations serialize
on an organization-scoped advisory lock (ADR-022 D5 precedent, P22-02).
Deactivation blocked while ACTIVE children exist; no cascade; products keep
historical references; assigning an INACTIVE category is refused.

### Attributes
Typed definitions: text | decimal | integer | boolean | enum. Enum options are a
controlled JSONB list, APPEND-ONLY (trigger). `code`, `value_type`,
`is_variant_defining` are IMMUTABLE (trigger) because combination keys and stored
values depend on them. Decimal values use NUMERIC(18,6); floats are refused.
Optional min/max ranges apply to decimal/integer only.

### Variants
Child entities of one product. `combination_key` is the canonical sorted
`code=token` string of the DEFINING attributes; `uq_product_variant_combination`
enforces one variant per combination per product. At least one defining attribute
is required. Defining values and the key are IMMUTABLE (trigger): a changed
combination is a NEW variant, never a silent re-identification. Descriptive values
are updatable. A product with no variants is valid.

### Codes
Trim + uppercase + `^[A-Z0-9][A-Z0-9._/-]*$`, unique per organization, MUTABLE
(P0.3 D14: posted documents snapshot master values, so corrections cannot rewrite
history). Attribute/option codes are lowercase snake and immutable.
Duplicate NAME detection is advisory warnings only; never merges.

### Units of measurement — deliberately absent (P22-01)
No unit column, token, dimension or conversion factor exists here. P2.3 owns UoM
and will attach the product base unit via a new expand-contract migration.
`config.org.default_unit` remains a display preference with no conversion meaning.

### Error codes
| Code | HTTP |
|---|---|
| mdm.product_not_found / mdm.category_not_found / mdm.variant_not_found / mdm.attribute_not_found | 404 |
| mdm.product_invalid / mdm.category_invalid / mdm.variant_invalid / mdm.attribute_invalid / mdm.attribute_value_invalid / mdm.category_depth_exceeded | 422 |
| mdm.product_conflict / mdm.category_conflict / mdm.category_inactive / mdm.category_cycle / mdm.category_has_active_children / mdm.product_inactive / mdm.variant_conflict / mdm.variant_inactive / mdm.attribute_conflict / mdm.attribute_inactive | 409 |

### Known gaps (recorded)
Attribute definitions are organization-wide; per-category applicability is a
future governance extension (P2.5). Adding a NEW variant-defining attribute does
not rekey existing variants (P22-04). Offset pagination + org-bounded ILIKE
substring search (no pg_trgm). Command handlers return ORM rows; routes convert
via queries (P15-12 debt). No base unit until P2.3.

## P2.3 units of measurement

Owns additionally: UnitOfMeasure, ProductUnit, ProductUnitConversion
(migration 0027).

### Dimensions and canonical units
Code-owned catalogue (TEXT+CHECK): mass/length/area/volume/count/time.
Canonical per dimension: KG, M, M2, L, PC, S. Canonical rows: factor = 1
(CHECK), one per org+dimension (partial unique), cannot be deactivated
(trigger + app).

### Ownership and provisioning
ALL unit rows are organization-owned (ADR-014; no shared rows). The 15-unit
SI catalogue lives in uom_catalogue.py and is materialized per org by the
idempotent POST /units/provision-standard command (advisory lock; no-op emits
no audit). MAUND is NEVER seeded: its factor is an [O] decision each org
records explicitly (historical derivation 576/7 lb x 0.45359237 =
37.32417216 kg exact is documented in docs, not code). Custom codes may not
collide with reserved catalogue codes.

### Immutability
Unit code/dimension/factor/canonical/system flags are immutable FOREVER
(trigger). Redefinition = new unit code. Units referenced by active product
assignments or conversions cannot be deactivated. Packaging factors are
immutable; history via soft-deactivation + partial unique ACTIVE pair
(superseded rows preserved; reactivation conflicts while a newer active pair
exists). Universal-vs-packaging asymmetry is deliberate: universal factors
are org-wide shared definitions; packaging is product-scoped and versioned
by deactivation.

### Conversion mathematics
Q_t = Q_s x F_s / F_t. Decimal localcontext(prec=28); NO intermediate
quantize; ONE final quantize to scale 12 ROUND_HALF_EVEN. Identity
short-circuit is exact. Reverse is derived, never stored. Input/result
envelope: finite, scale <= 12, |x| < 10^12 (NUMERIC(24,12) shape; P23-01
deviation from the (18,6) rate ladder so the exact maund and micro prefixes
are representable). Positive result quantizing to zero ->
mdm.conversion_underflow; envelope breach -> mdm.conversion_overflow.
Responses carry result, canonical_result, both factors, scale, mode, and
per-value rounding flags. Read-only conversions are unaudited (P1.4).

### Product integration
mdm.product_unit: membership pattern (unique pair ever), one ACTIVE base
(partial unique + CHECK base=>active), first active assignment auto-base,
base switch = demote->flush->promote inside the IntegrityError boundary,
base cannot be deactivated directly. All active assignments share the base
dimension (app check under product lock + trigger backstop). Canonical
STORAGE remains the dimension canonical (kg) per P0.3; the base unit is the
product's native expression. Packaging bridges (e.g. BAG->KG 50) are
product-scoped rows, never universal factors.

### Error codes
| Code | HTTP |
|---|---|
| mdm.unit_not_found / mdm.product_unit_not_found / mdm.product_conversion_not_found | 404 |
| mdm.dimension_invalid / mdm.unit_invalid / mdm.factor_invalid / mdm.quantity_invalid / mdm.conversion_incompatible / mdm.conversion_underflow / mdm.conversion_overflow / mdm.product_unit_invalid / mdm.product_conversion_invalid | 422 |
| mdm.unit_conflict / mdm.unit_inactive / mdm.unit_canonical / mdm.unit_in_use / mdm.product_unit_conflict / mdm.product_conversion_conflict | 409 |

### Known gaps (recorded)
No density-based mass/volume conversion (out of scope). No transaction-level
quantity ledger (later modules MUST snapshot unit factor + code at posting;
P0.3 D14). Packaging factor changes require deactivate+create (audit trail
preserves history). hypothesis not used: deterministic seeded property grids.

## P2.5 governance and import

Owns additionally: ImportJob, ImportRow (migration 0029).

### Core principle
An import NEVER bypasses business rules. Every write is delegated to the
existing P2.1-P2.3 command handler, which already enforces authorization,
tenancy, validation, audit and database constraints. The importer is an
orchestrator, not a second implementation.

### Supported entity types and dependency order
unit -> product_category -> product_attribute -> party -> product ->
product_unit -> product_conversion. ONE entity type per job. Run jobs in that
order. Within a file, order rows parents-first.

DEFERRED (P25-01): warehouse, storage_location, product_variant, party_contact,
party_address, party_role. Warehouse/location import would require exporting org
COMMAND handlers through the org facade and carries branch semantics deferred by
ADR-025. Variants need structured multi-attribute payloads.

### Transaction semantics (P25-02)
Create-only. PER-ROW transactions, because the delegated handlers commit.
Execution is PREVIEW-GATED: a job with any blocking row cannot be approved or
executed. Partial success is explicit: created / already_exists / failed counts
are persisted per row and per job. Already-committed rows are never rolled back.

### Idempotency
Record-level identity comes from EXISTING unique constraints: code per org for
category/product/attribute/unit, the (product, unit) pair, the active conversion
pair, and external_ref (REQUIRED for party imports). Re-execution retries only
pending/failed rows; an existing record is reported already_exists, never
duplicated. A file fingerprint is diagnostic metadata, NOT job identity.

### Concurrency (P25-03, declared deviation)
Execution holds a SESSION-scoped pg_try_advisory_lock across the per-row commits.
A transaction-scoped lock (ADR-009) would be released by the first handler commit.
The lock is released in finally. A second executor gets mdm.import_busy.

### Files and retention
CSV only, raw text/csv body (no multipart dependency, P25-04). Uploaded files are
NEVER written to disk. Limits: 1 MiB, 1000 rows, 32 columns, 2000 chars/cell,
UTF-8 (BOM tolerated), NUL rejected, strict CSV dialect. Only the bounded mapped
payload is persisted, and it is cleared once a row is created. Abandoned
`uploaded`/`preview_ready` jobs expire to the terminal `expired` state after the
owner-approved 90-day window (D10); payload bytes are removed while job, row,
and audit history remain.

### Security
Headers ARE field names, validated against a code-owned registry. Protected
columns (identity, tenancy, audit, lifecycle, derived) are rejected. References
resolve by CODE inside the caller's organization only, so a file cannot name
another tenant's UUID. Export neutralizes spreadsheet formula injection by
prefixing a quote in the generated CSV; stored values are never altered.

### Audit
Actions: import.created/previewed/approved/executed/finished/failed/expired,
import.payloads_purged, master_data.exported. Category business, staged in the
same transaction as the metadata change. File contents are never logged.
Governance scans are read-only and unaudited (P1.4).

### Required capabilities (P25-31)
An import is NOT a privilege-escalation path. Every write delegates to the
existing handler, which re-checks its own capability (AC-02). The actor therefore
needs the import capability AND the target entity's create capability:

| entity_type | import capability | ALSO required |
|---|---|---|
| party | imports.preview / imports.execute | mdm:parties.create |
| product_category | imports.preview / imports.execute | mdm:product_categories.manage |
| product_attribute | imports.preview / imports.execute | mdm:product_attributes.manage |
| product | imports.preview / imports.execute | mdm:products.create |
| unit | imports.preview / imports.execute | mdm:units.manage |
| product_unit | imports.preview / imports.execute | mdm:product_units.manage |
| product_conversion | imports.preview / imports.execute | mdm:product_conversions.manage |

`adapters.require_entity_capability` is called by BOTH preview and execution, so
a preview can never approve work the actor may not perform. Upload
(imports.create) and reading reports (imports.read) do not create master data and
do not require the entity capability.
