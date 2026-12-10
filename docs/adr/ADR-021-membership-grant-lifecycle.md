# ADR-021: Membership Revocation Cascades to Grants

Status: Accepted (owner directive, 2026-12-04)
Date: 2026-12-04
Refines: ADR-019. Relates to: ADR-010, ADR-014.

## Context

Audit finding P1.2-R5: revoking a membership set is_active false but left its grants
unrevoked. Granting membership again reactivated the same membership row, immediately
restoring every previously held role. Privileges that had been removed from a user
effective access could silently return.

## Decision

1. Revoking an organization membership revokes every unrevoked grant belonging to that
   membership, in the SAME transaction.
2. Revocation is soft. Grant rows are retained with revoked_at set, preserving history.
3. Reactivating a membership restores the membership only. It restores NO grants.
4. Regaining roles after reactivation requires a fresh, explicitly authorized role
   assignment through the normal grant command and its escalation guard.
5. Grants belonging to memberships in OTHER organizations are never touched.

## Rationale

Least privilege and least surprise. This mirrors the session policy in ADR-020 and the
account-deactivation policy: removing access must not be reversible by an unrelated
administrative action. Restoring privileges must always be an explicit authorized act.

## Consequences

- handle_revoke_membership becomes a cascading operation.
- handle_grant_membership reactivates the membership row and nothing else.
- Effective-permission resolution is unchanged: it already requires unrevoked grants.
- Historical grant rows accumulate; retention is a later concern, not a delete path.

## Refinement (P1R-2 8.5, owner directive 2026-12-10)
Repeated revocation of an already-inactive membership with no stale
organization grants is an IDEMPOTENT 204 no-op and emits NO duplicate audit
event. A stale unrevoked organization grant on an inactive membership is
still repaired (revoked) and audited once. Regression:
tests/integration/iam/test_membership_revoke_idempotency.py.

## Verification required

Tests proving revocation removes access and stamps every grant, that reactivation
restores nothing, that a fresh authorized grant works afterwards, that other-organization
grants are untouched, and that grant history is preserved rather than deleted.
