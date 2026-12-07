# ADR-024: Platform Authority Is Independent of Organization Membership Lifecycle

Status: Accepted (owner directive, 2026-12-07)
Date: 2026-12-07
Refines: ADR-020. Does not supersede ADR-010 or ADR-014.

## Context

Batch A2 confirmed that an organization administrator could revoke a platform role
grant, and that membership revocation could cascade platform grants away. Even if
the cascade were blocked, platform resolution still required an active organization
membership, so an organization-scoped membership revocation could silently disable
a platform administrator.

## Decision

1. Platform authority is GLOBAL. It is resolved from an unrevoked grant of an active
   platform role to an active global user. It is NOT gated on the active state of any
   organization membership.
2. Organization-scoped grant commands must never revoke, cascade, or otherwise mutate
   platform grants.
3. Platform grant revocation requires the explicit platform capability
   `iam:platform.roles.revoke`.
4. Platform grant creation remains bootstrap-only in Phase 1. No ordinary organization
   API may create platform authority.
5. A platform grant may physically reference a membership row because the existing
   grant chain is reused, but its lifecycle is logically independent of that
   membership's organization-scoped active state.

## Consequences

- Revoking an organization membership removes organization authority only.
- A platform administrator cannot be accidentally locked out by organization-scoped
  membership operations.
- Global user deactivation remains the platform-level kill switch.
- Full schema decoupling of platform grants from membership rows is deferred.

## Verification

`backend/tests/integration/iam/test_platform_authority_protection.py` proves:
organization administrators cannot revoke platform grants; membership revocation
preserves platform authority; platform-only revocation works; ordinary organization
role revocation still works; global role discovery does not imply management authority.
