# ADR-019: IAM Authorization Scoping and Permission Identifiers

Status: Accepted (owner approved decisions D-02 and D-03 on 2026-12-03)
Date: 2026-12-04
Refines: ADR-010 (Accepted), ADR-014 (Accepted), P0.2 D7, P0.3 D10. Does not supersede them.

## Decisions
1. Permission identifiers keep the approved colon contract and add resource granularity:
   module:resource.action, for example iam:users.read. Error codes stay module.snake_case.
2. Grants are organization-scoped now. iam.membership.org_id and iam.grant.org_id are
   UUID NOT NULL with NO foreign key, because the org module arrives in P1.3.
   P1.3 adds the FK via expand-contract. Branch-level grants are deferred to P1.3.
3. No platform-level superuser bypass exists. Every authority is organization-scoped.
   Initial administration is bootstrapped by an explicit, audited CLI, never by an API.
4. No permission caching. Effective permissions are resolved per request so that
   revocation and role changes take effect immediately.

## Consequences
- Temporary referential gap on org_id is a DECLARED deviation, closed by P1.3.
- Cross-table scope invariants are enforced in the database: a composite foreign key ties
  grant.org_id to membership.org_id, and a trigger rejects grants whose custom role belongs
  to a different organization.
- System roles are global (org_id NULL); custom roles are organization-owned.

## Supersession note (2026-12-04)
Decision 3 is refined by ADR-020. Organization-scoped authority is unchanged, but
global account activation and deactivation now require an explicit platform
capability resolved only from platform roles. This is not a superuser bypass.
Decision 2 grant lifecycle is refined by ADR-021: membership revocation cascades
to its grants, and reactivation restores no grants.

## Supersession note (2026-12-07)

Decision 2's branch-level grant expectation is refined by ADR-025. Phase 1 grants
remain organization-scoped. Branch-level authorization is formally deferred, and
branch-sensitive business modules are blocked until it is implemented and tested.
