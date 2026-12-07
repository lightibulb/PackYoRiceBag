# org module charter

Profile: lean (P0.2 D4). Schema: `org`.
Owns: Organization, Branch, Warehouse. Depends on: iam (authorization).
Must never modify: any business ledger or inventory record.

## Public interface

- `application.commands.branches.handle_create_branch` / `handle_deactivate_branch`
- `application.commands.warehouses.handle_create_warehouse` / `handle_deactivate_warehouse`
- `application.queries.list_branches` / `list_warehouses` / `branch_view` / `warehouse_view`

## Hierarchy invariant

Organization -> Branch -> Warehouse. A warehouse's organization MUST match its
branch's organization, enforced by the composite foreign key
`fk_warehouse_branch_org` referencing `org.branch(organization_id, id)`.

Codes are unique per organization (`uq_branch_org_code`, `uq_warehouse_org_code`).
Organization codes are globally unique (`uq_organization_code`).

Deletion is RESTRICT everywhere; deactivation preserves historical references.
A warehouse describes PHYSICAL LOCATION, never inventory ownership.

## Error codes

Organization-scoped operations reuse `iam.forbidden` / `iam.membership_required`
from the authorization layer, plus `iam.grant_conflict` for duplicate codes.

## Known drift

`org/api/routes.py` converts domain errors to `HTTPException`, bypassing the central
RFC 9457 problem+json handler used by iam, fiscal, and config. Recorded as an
architecture-drift finding; not silently changed during P1.5.

## Batch C lifecycle rules (2026-12-07)

Statuses: active | inactive.

- Inactive organization rejects new or activated branches and warehouses.
- Inactive branch rejects new or activated warehouses.
- Branch deactivation is blocked while any active warehouse exists.
- Organization deactivation is blocked while any active branch exists.
- Warehouse activation requires an active organization and active branch.
- Canonical lock order: organization -> branch -> warehouse.

Branch-level authorization is formally deferred by ADR-025. Org permissions are
organization-wide in Phase 1; branch_id filters are not security boundaries.
