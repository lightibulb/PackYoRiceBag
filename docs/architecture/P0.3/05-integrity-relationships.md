# D5. Integrity and Relationship Standards

## Foreign keys
Standard FKs for all real relationships. Cross-module FKs allowed for integrity (single DB).
Referential actions: RESTRICT/NO ACTION default. NO CASCADE on posted accounting/inventory history.
SET NULL only for optional refs where history is preserved via snapshot; never on required history.

## Unique and check constraints
Unique constraints for business uniqueness (document number per series, source posting ref,
idempotency key scope). CHECK for single-row invariants (debit/credit >= 0, exactly one non-zero;
qty > 0; on_hand >= 0; reserved <= on_hand). An ordinary CHECK CANNOT aggregate multiple rows in
another table to enforce journal balance — explicitly rejected as a claim (P0.1 ADR-008).

## Not-null
Required business fields NOT NULL. Nullable FK appropriate only for genuinely optional relationships
(e.g., lot_id nullable for commingled bulk balance; owner_party_id nullable meaning mill-owned).
A nullable FK that is "sometimes required depending on status" indicates a modelling problem; use
explicit subtype tables or conditional CHECK, not ambiguous nulls.

## Composite FKs for org consistency
Org-scoped tables carry org_id NOT NULL. Parent tables expose UNIQUE(org_id, id) as composite FK
target. Child FKs reference (org_id, parent_id) -> (org_id, id) so a child cannot point to a parent
in another organization. Branch-scoped tables carry branch_id and composite FK to branch(org_id, id).
This is referential integrity, NOT RLS (ADR-014). Overhead of redundant UNIQUE accepted.

## Soft delete and immutability
Master data: archived_at + is_active; never physical delete if referenced by history.
Posted documents, journal lines, stock movements, audit: NEVER physical delete via ordinary ops.
Corrections are reversals/compensating records. Immutability enforced by:
- app service rules (no edit/delete endpoints for posted records),
- triggers rejecting UPDATE/DELETE on posted rows,
- grants: INSERT+SELECT only on always-append ledgers (stock_movement, audit_log);
  journal_line draft editable, posted blocked by trigger.

## Polymorphic references
Avoid polymorphic FKs that cannot enforce RI. Exception: audit_log and attachments may reference
records by (schema, table, record_id) text + UUID without FK, because audit must outlive referenced
records and attachments are cross-cutting. This exception is documented; no other polymorphic FK
without ADR.
