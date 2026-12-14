# Changelog

## Unreleased
### Added
- P1.1 application foundation: FastAPI app factory, PYRB_-prefixed validated configuration,
  structured JSON logging with correlation ids and redaction, RFC 9457 problem+json errors,
  /healthz and /readyz, SQLAlchemy 2.0 sync engine/session foundation (PostgreSQL 17,
  READ COMMITTED), Alembic wiring with zero revisions, pytest foundation, quality scripts,
  CI skeleton, continuity docs, ADR-016 (Proposed).

### Deliberately not added
- No business modules, no business tables, no authentication, no frontend scaffold.
- No uuid6 dependency: ADR-P0F1-001 is still Proposed (P0.F.2/03), so platform/ids.py is deferred.


### P1.2 Security Remediation (authored, pending CI verification)
- R1: Cross-org user administration reworked. Platform capability required (ADR-020).
- R2: Account deactivation now revokes all sessions atomically.
- R3: Concurrent failed-login accounting uses FOR UPDATE + post-hash critical section.
- R4: Role permission assignment and revocation are separately authorized.
- R5: Membership revocation cascades to grants (ADR-021). Reactivation restores nothing.
- R6: Frozen catalogue contract test pins migration 0003 seed data.
- R7: ORM metadata reconciled with migration constraints and indexes.
- R8: Scope columns immutable via BEFORE UPDATE triggers (migration 0005).
- R9: Session last_seen updates are monotonic under concurrency.
- R10: Documentation reconciled with implementation.
- New migrations: 0004 (platform role scope), 0005 (scope immutability).
- New ADRs: ADR-020 (platform admin), ADR-021 (membership cascade).
- Breaking: removed org-scoped POST /api/v1/iam/users/{id}/deactivate and /activate.
- Added: platform endpoints under /api/v1/iam/platform/users/{id}/deactivate|activate.

## P1.5 Fiscal Periods and System Configuration (authored; CI verification pending)

### Added
- Fiscal years and periods with HALF-OPEN date intervals [start, end).
- Period lifecycle: open/closed, controlled close and reopen with mandatory reason.
- Deterministic monthly/quarterly/annual period generation from any year start.
- Reusable date-to-period policy for future modules, with optional row locking.
- Pre-close validator extension point (zero validators shipped).
- Typed, scoped system configuration with a code registry and DB-stored values.
- Configuration precedence branch -> organization -> system -> code default.
- Optimistic concurrency on configuration updates via a version column.
- Migrations 0011 (fiscal), 0012 (fiscal permissions + audit fiscal category),
  0013 (config values), 0014 (config permissions).
- ADR-022 and ADR-023, both Proposed pending owner ratification.

### Changed
- Audit event category CHECK extended to admit 'fiscal'.

### Not implemented (explicitly out of scope)
- General ledger, journals, financial statements, posting workflows.
- Procurement, inventory movements, stock valuation, production, sales.
- Tax calculation, FBR withholding, currency conversion, exchange rates.
- Unit-of-measure conversion engine. org.default_unit is display preference only.

## P1 comprehensive remediation (batches A-M)

### Security and correctness
- Platform authority decoupled from organization membership lifecycle (ADR-024).
- Session validity decided on the row observed under the lock; canonical
  iam.user-before-iam.session lock order removes a deadlock cycle.
- Membership revocation and role-grant paths serialize on the membership row;
  role permission replacement recomputes its diff under a role lock.
- Organization lifecycle integrity with database backstop triggers.
- Configuration branch capabilities enforced; no inheritance from organization
  capabilities; invalid branch identifiers rejected instead of widening scope.
- Fiscal period type validated at the command boundary; fiscal year close added.
- Integrity errors are no longer disguised as unrelated domain conflicts.

### Added
- Organization provisioning and a reproducible fresh-install bootstrap.
- Platform-wide audit retrieval, separate from the organization trail.
- Two-tier module facades and owner-only cross-module writes (ADR-026).
- Least-privilege CI database roles and a marker-union anti-green-washing gate.
- ORM/schema parity, error-taxonomy uniqueness, and audit-action catalogue gates.

### Changed
- org routes no longer convert domain errors to generic HTTP errors; stable
  org.* codes reach clients unchanged.
- org.locale default changed from en-PK to neutral en.
- Timezone and locale configuration values are really validated.
- Migrations 0015-0023, including constraint-name normalization.

### Breaking
- Tests asserting the legacy org LookupError contract now assert org.* domain
  errors. Assertions were corrected, not weakened.

### Known limitations (recorded, not hidden)
- Locale validation does not verify IANA registry membership.
- identity_digest is unsalted SHA-256 and is dictionary-attackable.
- Branch-level authorization is NOT implemented (ADR-025).
- Fiscal year reopen is not implemented.
- requirements.lock is still absent; CI actions are tag-pinned, not SHA-pinned.

## P1R-2 — Security, Authorization & Migration Closure (applied; CI verification pending)
### Security
- Role creation: initial permissions require ROLE_PERMISSIONS_ASSIGN (R4 complete).
- All IAM mutation commands enforce their own capabilities (direct-invocation safe).
- Platform administrator continuity: self-revocation refused, last-admin protected
  under a transaction-scoped advisory lock; denials audited (ADR-027).
- One-time installation bootstrap: PK-guarded singleton + advisory lock, atomic,
  complete-catalogue validation, audited; break-glass extension flag (migration 0024).
- Inactive-organization write policy centralized with explicit exemptions (ADR-028).
- Precise IntegrityError translation; unexpected failures stay observable.
### Changed
- Complete RFC 5646 locale grammar (extlang, grandfathered, duplicate rejection).
  Contract correction: en-USA is well-formed-unregistered, no longer "malformed".
- /api/v1/config/keys requires authentication (breaking for anonymous consumers).
- Membership revocation idempotent; no duplicate audit events (ADR-021 refinement).
- CI: lockfile hard-fail; actions SHA-pinned; populated legacy-upgrade mandatory gate.
- ADR-016 Accepted with minimum operational requirements.
### Known limitations
- requirements.lock still absent (owner action; CI blocks until generated).
- identity_digest unsalted (accepted risk, owner ratification requested).
- Branch-level authorization NOT implemented (ADR-025).

## P2.1 Parties & Business Relationships (authored, re-audited; CI verification pending)
### Added
- mdm module (lean): Party, PartyRole, PartyContact, PartyAddress; migration 0025.
- Organization-owned tenancy: composite child FKs + scope/type/role-code
  immutability triggers; one-primary-active partial unique indexes.
- Controlled role catalogue (customer/supplier/farmer/broker/transporter/
  service_provider); assign=create-or-reactivate; soft deactivate; audit history.
- 8 mdm:* permissions (frozen seed), 14 mdm.* audit actions (business category),
  18 REST endpoints, advisory duplicate warnings, external_ref per-org uniqueness.
- Tests: unit rules/catalogues/migration-name gate; PG integration incl. API,
  IDOR, mass assignment, audit atomicity, inactive-org policy; 5 concurrency proofs.
### Changed
- Redaction: `phone` substring added (defense in depth).
- provision_ci_roles.py: mdm schema grants. Architecture gates extended additively.
### Re-audit fixes (vs first authoring)
- F1 primary-switch flush ordering (integrity bug); F2 Pydantic model order;
  F3 route imports; F4 error classes; F5 child org FK indexes; F6 coded guards;
  F7 local drift gate; F8 explicit markers.
### Not implemented (explicitly out of scope)
- Products/variants, UoM, locations, procurement, weighbridge/QC, inventory,
  production, costing, sales, AR/AP, credit/terms/advances, commissions, fleet,
  tax logic, party merging, CRM, AI matching.

## P2.2 Products & Product Variants (authored; CI verification pending)
### Added
- mdm product catalogue: ProductCategory, Product, ProductAttribute, ProductVariant,
  ProductVariantAttribute; migration 0026.
- Controlled product types (goods|service); hierarchical organization-scoped
  categories with DB cycle/self-parent/depth protection.
- Typed attribute definitions (text/decimal/integer/boolean/enum) with append-only
  enum options, optional numeric ranges, immutable identity fields.
- Variants with canonical combination keys and a per-product unique constraint;
  defining attributes and keys immutable; descriptive values updatable.
- 7 mdm:product* permissions (frozen seed), 17 mdm.product* audit actions
  (business category), 26 REST endpoints, advisory duplicate-name warnings.
- Tests: unit rules/typing/frozen catalogue/migration-name gate; PG integration
  (lifecycle, hierarchy, variants, tenant isolation, API, audit atomicity,
  inactive org); 3 concurrency proofs.
### Changed
- mdm facade and api facade extended additively; import-linter purity contract
  extended to product_rules; schema-parity and migration-history gates extended.
### Not implemented (explicitly out of scope)
- Units of measurement/conversions (P2.3), warehouses/locations (P2.4), governance
  import (P2.5), inventory, production, procurement, sales, costing, accounting,
  tax, barcode scanning, external integrations, AI classification.

## P2.3 Units of Measurement & Conversions (authored; CI verification pending)
### Added
- mdm units: UnitOfMeasure, ProductUnit, ProductUnitConversion; migration 0027.
- Controlled dimensions (mass/length/area/volume/count/time); canonical unit
  per dimension; 15-unit SI catalogue materialized per org by an idempotent
  provisioning command. MAUND org-defined, never seeded ([O] seam).
- Deterministic Decimal conversion service: canonical-factor model, context
  28, single quantize scale 12 HALF_EVEN, identity exact, explicit
  underflow/overflow errors, rounding flags in responses.
- Product base unit + permitted units (dimension-guarded, one active base);
  product-scoped packaging conversions (immutable factor, active-pair
  uniqueness, history via deactivation).
- 4 mdm unit permissions (frozen seed), 12 audit actions, 18 REST endpoints.
- Tests: catalogue/frozen-seed/rules/math (exact anchors + derived-bound
  property grids), migration-name/no-concatenation/no-float gate; PG
  integration (lifecycle, conversion API, product units, packaging, tenant
  isolation, audit atomicity, inactive org); 4 concurrency proofs.
### Not implemented (explicitly out of scope)
- Density conversions, inventory/stock, procurement, production, costing,
  sales, accounting, tax, FX, formula engines, P2.4 locations, P2.5 import.

## P2.4 Warehouses, Storage Locations & Operational Structure (authored; CI pending)
### Added
- org.storage_location: configurable physical hierarchy extending the accepted
  P1.3 Organization -> Branch -> Warehouse chain; migration 0028.
- Two composite self-FKs (same organization AND same warehouse), scope/type
  immutability + cycle/depth/leaf-parent/active-parent/active-warehouse trigger.
- Controlled location types (8, immutable, no `other`) and purposes (9, mutable,
  `other` allowed); optional integer floor_level locator.
- Depth-bounded, node-bounded hierarchy retrieval (ancestors, subtree) with one
  query per level; warehouse-scoped code uniqueness; childless-only reparenting.
- 5 org:locations.* permissions (frozen seed), 5 org.storage_location.* audit
  actions (organizational category), 9 REST endpoints.
- Tests: unit rules/frozen-seed/AST migration-name gate; PG integration
  (lifecycle, hierarchy, tenant isolation, API, audit atomicity, inactive
  warehouse/org); 4 concurrency proofs.
### Changed
- org.warehouse gains ONLY uq_warehouse_org_id (composite-FK target). No column,
  command, DTO or API change. org facade extended additively (optional).
### Not implemented (explicitly out of scope)
- Inventory balances/movements/lots/reservations/ownership/valuation, capacity
  and live utilization, procurement, weighbridge, production, sales, picking,
  barcode/RFID, GPS, fleet, WMS workflows, P2.5 import/governance.

## P2.5 Master Data Governance & Import (authored; CI verification pending)
### Added
- mdm.import_job / mdm.import_row; migration 0029 with a DB-enforced state machine
  and a CHECK that makes preview a precondition of approval/execution.
- CSV import pipeline: parse -> header validation -> field validation -> reference
  resolution by CODE -> duplicate/existence classification -> preview -> approve ->
  execute. Every write delegates to the EXISTING command handlers.
- Create-only, preview-gated, per-row transactions with explicit partial-success
  reporting; idempotency from existing unique constraints plus row state.
- Read-only governance scan (duplicate names, inactive references, missing base
  unit, missing role) and permission-controlled CSV export with spreadsheet
  formula neutralization that never alters stored values.
- Import templates generated from the code-owned field registry.
- 6 permissions (frozen seed), 6 audit actions, 11 REST endpoints.
- Tests: unit (CSV/limits/headers/validation/formula/frozen seed/AST drift gate);
  PG integration (lifecycle, idempotency, blocking, parents-first, triggers, audit
  atomicity, tenant isolation, protected headers, export round-trip); 2 concurrency
  proofs.
### Not implemented (explicitly out of scope)
- Warehouse/location/variant/contact/address/role import (P25-01), updates and
  merging, XLSX, async workers, cancellation, and every transactional module.
