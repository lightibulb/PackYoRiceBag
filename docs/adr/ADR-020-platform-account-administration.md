# ADR-020: Platform-Level Account Administration

Status: Accepted (owner directive, 2026-12-04)
Date: 2026-12-04
Refines: ADR-019 decision 3. Does NOT supersede ADR-010 or ADR-014.

## Context

iam.user is a GLOBAL record with no org_id. Organization membership is expressed by
iam.membership. The P1.2 audit finding R1 showed that an organization-scoped permission
was being used to mutate a global account. The first remediation required only that the
target have a membership in the actor organization. The owner rejected that boundary as
insufficient: an organization administrator must not control a global account at all,
because doing so affects every other organization the user belongs to.

## Decision

1. Organization administrators may administer MEMBERSHIP only, within their own
   organization. They may not activate or deactivate a global iam.user record.
2. Global account activation and deactivation require a distinct PLATFORM capability,
   separate from every organization-scoped capability:
     iam:platform.users.deactivate
     iam:platform.users.activate
3. Platform capabilities are never conferred by organization-scoped permission
   resolution. They resolve only from roles explicitly marked as platform roles.
4. A platform role is global (org_id IS NULL) and system-owned (is_system true).
5. Platform-level deactivation invalidates every outstanding session for the account,
   across all organizations, in the same transaction as the status change.
6. Reactivation never resurrects a previously issued session.

## Refinement of ADR-019

ADR-019 decision 3 states that no platform-level superuser bypass exists and that every
authority is organization-scoped. That remains true for BUSINESS authority. ADR-020 adds
a narrow, explicitly named platform capability for global account lifecycle only. It is
not a superuser bypass: it is an ordinary permission, granted through an ordinary role
and grant, resolved per request, and fully auditable. ADR-019 carries a supersession note.

## Consequences

- The organization-scoped routes POST /api/v1/iam/users/{id}/deactivate and /activate are
  REMOVED. This is a deliberate breaking API change directed by the owner.
- Platform endpoints are added under /api/v1/iam/platform/users/{id}/deactivate|activate.
- iam.role gains is_platform BOOLEAN NOT NULL DEFAULT false via migration 0004.
- Organization-scoped effective-permission resolution excludes platform roles and
  platform codes, so an organization administrator can never grant platform authority.
- A platform capability is conferred through a grant to one of the actor memberships.
  No platform grant table is invented; the existing grant chain is reused.

## Verification required

Negative tests proving an organization administrator cannot deactivate or activate a
global account, that platform authority cannot be obtained from an organization role,
and that platform deactivation revokes sessions in every organization.
