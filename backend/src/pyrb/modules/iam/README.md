# iam module charter

Profile: full (P0.2 D4). Schema: iam. Owns: User, Session, Role, Permission,
RolePermission, Membership, Grant. Depends on: org (built).
Must never modify: any business ledger.

## Public interface

- application.commands.session.handle_validate_session -> Principal
- application.commands.platform_users.handle_platform_set_user_active -> User
- application.authorization.authorize / authorize_platform / resolve_permissions /
  resolve_platform_permissions
- application.queries.list_roles / list_permissions / list_org_users
- application.commands.{auth,users,roles,grants,session,platform_users}

## Authorization model (ADR-010, ADR-019, ADR-020, ADR-021)

User -> Membership(user, org) -> Grant(membership, role) -> Role -> RolePermission -> Permission.
Effective permissions are resolved per request, never cached. Any broken link denies.

Organization-scoped authority:
- System roles are global (org_id NULL, is_system true) and read-only.
- Custom roles are organization-owned.
- Platform roles are global (org_id NULL, is_system true, is_platform true).
- No superuser bypass exists; the first admin is created by the bootstrap CLI.

Platform authority (ADR-020):
- Global account activation/deactivation requires iam:platform.users.activate or
  iam:platform.users.deactivate, resolved ONLY from roles marked is_platform.
- Organization administrators may NOT control global accounts.
- Organization administrators manage membership only (grant/revoke within their org).
- Platform deactivation revokes all sessions across every organization atomically.

Membership lifecycle (ADR-021):
- Revoking a membership cascades: all unrevoked grants of that membership are revoked
  in the same transaction.
- Reactivating a membership restores the membership row only. It does NOT restore
  previously revoked grants. Fresh role assignment must be explicitly authorized.
- Grant rows are soft-retained (revoked_at set), never deleted.

## Permission convention

Format: module:resource.action, for example iam:users.read.
Platform codes: iam:platform.users.activate, iam:platform.users.deactivate.
Values are owned by this module and declared in application/permissions.py.
CATALOGUE is the frozen P1.2 set seeded by migration 0003 (17 codes).
PLATFORM_CATALOGUE is seeded by migration 0004 (2 codes).

## Error codes

| Code | HTTP | Meaning |
|---|---|---|
| iam.authentication_failed | 401 | bad credentials or inactive account |
| iam.session_expired | 401 | session missing, expired or revoked |
| iam.csrf_invalid | 403 | CSRF token missing or wrong |
| iam.rate_limited | 429 | login rate limit exhausted |
| iam.forbidden | 403 | permission not held in this organization |
| iam.membership_required | 403 | no active membership for this organization |
| iam.escalation_denied | 403 | granting authority the actor does not hold |
| iam.role_protected | 409 | system/platform role cannot be modified |
| iam.role_not_found | 404 | role absent or foreign to this organization |
| iam.user_not_found | 404 | user absent or not in this organization |
| iam.permission_not_found | 404 | unknown permission identifier |
| iam.grant_conflict | 409 | duplicate or conflicting assignment |
| iam.self_lockout | 409 | cannot deactivate own account |
| iam.platform_authority_required | 403 | operation requires platform capability |

## Database constraints (migrations 0001-0005)

- uq_membership_user_org: one membership per user per org.
- uq_role_system_name / uq_role_org_name: partial unique indexes for role naming.
- uq_role_permission_role_perm: no duplicate permission on a role.
- uq_grant_active: partial unique index, one active grant per membership+role.
- ck_role_platform_scope: platform roles must have org_id NULL.
- ck_role_platform_system: platform roles must be system-owned.
- ck_permission_code_format: regex validation on permission codes.
- tg_role_org_immutable / tg_membership_org_immutable / tg_grant_scope_immutable:
  BEFORE UPDATE triggers preventing scope column mutation (migration 0005).
- fn_grant_role_scope: validates grant role/membership org consistency (migration 0003).

## Known temporary gaps

- membership.org_id and grant.org_id carry no foreign key until P1.3 creates
  org.organization.
- Branch-scoped grants are deferred to P1.3.
- handle_create_user still creates a global user record under an organization-scoped
  capability. Whether creation should also be platform-only is an open decision (P12R-04a).

## Reconciliation (Batch L, 2026-12-09)

Superseded claims removed:

- org **is** built. `iam.membership.org_id` has a real FK since migration **0007**.
- `iam.role.org_id` has a real FK and a **bidirectional** scope CHECK since **0020**:
  system roles have `org_id IS NULL`; custom roles have `org_id IS NOT NULL`.
- Branch-scoped grants are deferred indefinitely by **ADR-025**, not "to P1.3".

Catalogues: `CATALOGUE` (17, migration 0003), `PLATFORM_CATALOGUE` (2, 0004),
`PLATFORM_GRANT_CATALOGUE` (1, 0015). Platform grant lifecycle is governed by
ADR-024 and is independent of organization membership state.

Additional error codes: `iam.platform_grant_protected` (403),
`iam.platform_revoke_reason_required` (400).

Public interface (ADR-026): foreign modules import `pyrb.modules.iam` for
application/domain contracts and `pyrb.modules.iam.api` for HTTP wiring only.
Cross-module writes to iam tables go through
`iam.application.provisioning.provision_initial_admin`, which never commits.

## P1R-2 (2026-12-10)
Role creation with initial permissions requires iam:roles.permissions.assign.
Every mutation command enforces its own capability. Platform continuity:
ADR-027 (self-revocation refused, last-admin protected, advisory lock).
Installation one-time via iam.installation_state (0024). Membership
revocation idempotent (ADR-021 refinement). Inactive-org writes denied
except revocations/closeout (ADR-028). New error codes:
iam.platform_self_revocation, iam.platform_continuity_required,
iam.bootstrap_already_installed, iam.bootstrap_state_invalid (all 409).
