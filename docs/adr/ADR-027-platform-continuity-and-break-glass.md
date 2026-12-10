# ADR-027: Platform Administrator Continuity and Break-Glass

Status: Accepted (owner P1R-2 directive, 2026-12-10)
Refines: ADR-020, ADR-024. Does not supersede them.

## Decision
1. Continuity invariant: ordinary administrative operations may never reduce
   the number of EFFECTIVE platform administrators below one. Effective =
   active global user + unrevoked grant + active platform role carrying at
   least one active iam:platform.* permission (mirrors the resolver;
   membership.is_active is not consulted, per ADR-024).
2. Self-revocation of platform authority is categorically refused
   (iam.platform_self_revocation, 409). Stricter than the minimum policy.
3. The guard applies ONLY when the target is currently an effective admin.
   Removing a non-admin can never reduce the count and is never blocked,
   including on databases with zero platform administrators.
4. Serialization: transaction-scoped advisory lock iam.platform_authority,
   acquired FIRST in every authority-reducing path (platform grant
   revocation, global deactivation, bootstrap platform extension), before
   any row lock. Lock order: advisory -> iam.user -> iam.grant / iam.session.
   Session validation never takes this lock; the B2 order is unchanged.
5. Authorization remains request-time (PlatformContext, no caching).
   The under-lock continuity check is the concurrency guarantee: an actor
   whose authority vanished mid-flight still cannot remove the last admin.
6. Security-relevant denials (self-revocation, last-administrator) are
   audited in a dedicated transaction: iam.platform.role.revoke_denied.
7. Installation is one-time (iam.installation_state singleton, PK guard +
   advisory lock). Post-installation platform-admin creation is the
   break-glass / expansion path and requires the explicit operator flag
   --confirm-platform-admin-extension; it is audited with
   post_installation_extension: true.

## Break-glass (operational prerequisite, not a product feature)
If all platform administrators become unavailable, recovery is the
owner-run CLI with owner DB credentials:
python -m pyrb.modules.iam.bootstrap --org-id <org> --platform-admin \
  --confirm-platform-admin-extension --login <new> --name <name>
Safeguards: owner credential custody, change record, post-recovery audit
review. No API bypass, no hardcoded credentials.

## Verification
tests/integration/iam/test_platform_continuity.py and
tests/concurrency/test_platform_continuity_races.py (real PostgreSQL).

## Owner ratification
Ratified 2026-12-10T16:43:40Z (commit f04c216a4fee9a18fbf07859880eed083b235819). Self-revocation ban, break-glass flag, and the
inactive-org policy matrix are accepted as implemented and tested.
