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

## Reconciliation (Batch L, 2026-12-09)

The earlier "Known drift" claim was **factually wrong**. Starlette DOES dispatch
`HTTPException` to the registered central handler, so org routes never bypassed
RFC 9457. The actual defect was **code loss**: a domain 409 became
`platform.conflict`. Batch K removed the conversions; `AppError` now propagates
with its stable code.

Error codes: `org.organization_not_found`, `org.branch_not_found`,
`org.warehouse_not_found` (404); `org.organization_inactive`,
`org.branch_inactive`, `org.branch_has_active_warehouses`,
`org.organization_already_exists`, `org.code_conflict` (409).

A foreign resource is indistinguishable from a missing one, so denial leaks no
cross-tenant existence.

Boundary (ADR-026): this module writes ONLY `org.organization`, `org.branch`,
`org.warehouse`. Initial-administrator rows are written by iam's own provisioning
service inside the same transaction. `iam/bootstrap.py` creates organizations
through `org.application.provisioning`, not by inserting org rows itself.

## P1R-2 (2026-12-10)
New public facade export: lock_organization_for_share (locking DTO read
used by the centralized inactive-org write policy, ADR-028). Provisioning
integrity errors translated precisely (uq_organization_code,
uq_user_login_identity); unexpected failures propagate.
