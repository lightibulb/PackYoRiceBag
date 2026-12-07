# ADR-025: Branch-Level Authorization Is Formally Deferred

Status: Accepted (owner directive, 2026-12-07)
Date: 2026-12-07
Refines: ADR-010, ADR-014, ADR-019. Does not supersede them.

## Context

The architecture documents describe branch-scoped authority, but the implemented
Phase 1 grant model has no branch_id on grants, no branch scope in AuthorizationContext,
and no branch-aware permission resolver. Organization-wide permissions currently
authorize branch and warehouse administration.

Implementing full branch grants would change the authorization model, grant schema,
resolver, API dependencies, and every downstream module contract. That is not a safe
silent change inside a remediation batch.

## Decision

1. Phase 1 organization administration is ORGANIZATION-WIDE. A permission such as
   `org:branches.create` authorizes the operation across the whole organization.
2. Branch-level grants are NOT implemented. `branch_id` filters in read APIs are not
   security boundaries.
3. Branch-sensitive business modules are BLOCKED until branch-level authorization is
   implemented and tested. This includes procurement, inventory, production, sales,
   and finance operations whose authority must differ by branch.
4. Configuration branch permissions are reserved for the configuration remediation
   batch; they must not be treated as decorative catalog data.
5. Organization isolation remains mandatory and is enforced by organization-scoped
   commands, repositories, and composite foreign keys.

## Downstream restrictions

No Phase 2 business module may claim branch-level isolation until:
- grants carry branch scope or an equivalent approved mechanism;
- AuthorizationContext carries verified branch scope;
- the resolver evaluates branch permissions deny-by-default;
- cross-branch negative tests pass at API, application, and database layers.

## Consequences

- Phase 1 can be accepted as organization-isolated, but NOT branch-ready.
- Existing org branch/warehouse administration remains organization-wide.
- ADR-019 receives a supersession note pointing to this ADR.
