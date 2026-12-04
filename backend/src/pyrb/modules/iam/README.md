# iam module charter

Profile: full (P0.2 D4). Schema: iam. Owns: User, Session, Role, Permission,
RolePermission, Membership, Grant. Depends on: org (P1.3, not yet built).
Must never modify: any business ledger.

## Public interface
- application.principal.authenticate -> Principal
- application.authorization.authorize / resolve_permissions
- application.queries.list_roles / list_permissions / list_org_users
- application.commands.{auth,users,roles,grants}

## Authorization model (ADR-010, ADR-019)
User -> Membership(user, org) -> Grant(membership, role) -> Role -> RolePermission -> Permission.
Effective permissions are resolved per request, never cached. Any broken link denies.
System roles are global (org_id NULL) and read-only. Custom roles are organization-owned.
No superuser bypass exists; the first admin is created by the bootstrap CLI.

## Permission convention
module:resource.action, for example iam:users.read. Values are owned by this module and
declared in application/permissions.py; migration 0003 seeds them.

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
| iam.role_protected | 409 | system role cannot be modified |
| iam.role_not_found | 404 | role absent or foreign to this organization |
| iam.user_not_found | 404 | user absent |
| iam.permission_not_found | 404 | unknown permission identifier |
| iam.grant_conflict | 409 | duplicate or conflicting assignment |
| iam.self_lockout | 409 | cannot deactivate own account |

## Known temporary gaps
- membership.org_id and grant.org_id carry no foreign key until P1.3 creates org.organization.
- Branch-scoped grants are deferred to P1.3.
