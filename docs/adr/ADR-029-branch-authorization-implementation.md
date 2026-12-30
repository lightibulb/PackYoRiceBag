# ADR-029: Branch-Level Authorization Implementation Plan

Status: Proposed (B1–B5 branch schema/config implementation exists; owner approval for procurement/inventory branch-scope adoption not granted; 2026-12-30 practical direction: single-branch deployment deferral, multi-branch expansion requires branch grants)
Date: 2026-12-20
Refines: ADR-010, ADR-014, ADR-019, ADR-020, ADR-025. Supersedes ADR-025's deferral upon approval.

## 1. Context

ADR-010 requires "permission strings module:action scoped to org+branch". ADR-014 requires "branch-scoped grants; mandatory scoping in query services". ADR-025 formally deferred branch-level authorization because implementing it would change "the authorization model, grant schema, resolver, API dependencies, and every downstream module contract."

The config module already ships branch-scoped permission codes (`config:branch.read`, `config:branch.update`) but they cannot be meaningfully enforced because `AuthorizationContext` carries no branch scope and `resolve_permissions` resolves only organization-scoped permissions.

This ADR proposes the minimal change to add branch-level authorization while preserving all existing organization-scoped and platform authority.

## 2. Scope boundary: where organization authority stops and branch authority begins

**Organization authority** (existing, unchanged):
- Organization profile management (`org:organizations.*`)
- Branch creation and warehouse creation across the whole organization (`org:branches.create`, `org:warehouses.create`)
- Organization-wide membership management (`iam:memberships.*`)
- Organization-wide role management (`iam:roles.*`)
- Organization-wide configuration (`config:organization.*`)
- User activation/deactivation within the organization (`iam:users.deactivate`/`activate` — org-scoped, per ADR-020)

**Branch authority** (new):
- Branch-scoped configuration reads/writes (`config:branch.read`, `config:branch.update`)
- Branch-scoped business operations (future: inventory, procurement, production per branch)
- Warehouse operations within a specific branch

**Platform authority** (existing, unchanged, separate from both):
- Global account lifecycle (`iam:platform.users.*`)
- Platform organization provisioning (`iam:platform.organizations.create`)
- System configuration (`iam:platform.system_config.*`)

**Rule**: A permission is branch-scoped if and only if it operates on a resource that has a `branch_id` (`config.setting_value`, `org.warehouse`, future inventory/procurement rows). Branch-scoped permissions require a verified branch context. Organization-scoped permissions operate across all branches in the organization and do NOT confer branch authority.

## 3. Design across the seven required areas

### 3.1 Branch membership and assignment

New table: `iam.user_branch_assignment` (schema `iam`):

| Column | Type | Constraint |
|---|---|---|
| id | UUID | PK |
| user_id | UUID | FK -> iam.user.id |
| branch_id | UUID | FK -> org.branch.id |
| org_id | UUID | FK -> org.organization.id (composite FK with branch_id) |
| is_active | BOOLEAN | NOT NULL DEFAULT true |
| granted_by_id | UUID | FK -> iam.user.id (nullable) |
| created_at | timestamptz | NOT NULL server default now() |
| revoked_at | timestamptz | nullable |

- Partial unique index: `(user_id, branch_id) WHERE revoked_at IS NULL` (prevents duplicate active assignments, matching the `grant` pattern).
- Composite FK: `(branch_id, org_id) -> org.branch(id, organization_id)` (ensures the branch belongs to the org).
- Index: `ix_user_branch_assignment_user_id`, `ix_user_branch_assignment_branch_id`.

A user may be assigned to multiple branches within the same organization. Branch assignment is organization-scoped: you can only assign a user to a branch in an organization where the assigner holds the org-level capability to manage branch assignments.

New IAM permission codes (seeded by migration):
- `iam:branches.assign` — assign a user to a branch
- `iam:branches.revoke` — revoke a user's branch assignment

These are organization-scoped permissions (not branch-scoped), because managing branch assignments is an org-level administrative operation.

### 3.2 Server-validated active branch context

New domain type in `pyrb.modules.iam.domain.authorization`:

```python
@dataclass(frozen=True)
class BranchContext:
    """Verified actor authority within one branch of one organization.

    Built server-side from session + verified branch assignment. Never from client claims.
    """

    user_id: uuid.UUID
    org_id: uuid.UUID
    branch_id: uuid.UUID
    permissions: frozenset[str]
```

New API dependency `require_branch_permission(permission, branch_id)`:
1. Validates the authenticated principal (existing `require_authenticated`).
2. Validates the user has an active membership in the org (existing).
3. Validates the user has an active assignment to the given branch in that org (NEW: query `iam.user_branch_assignment`).
4. Resolves permissions for the `(user, org, branch)` tuple (NEW: resolver includes branch-scoped permissions).
5. Requires the specific permission (deny-by-default).

The `branch_id` is validated server-side against the assignment table — never trusted from the client. A client supplying a `branch_id` they are not assigned to gets `AuthorizationDeniedError`.

`AuthorizationContext` remains org-scoped for backward compatibility. `BranchContext` is a separate additive type for branch-scoped operations.

### 3.3 Deny-by-default branch permission evaluation

`resolve_permissions(session, user_id, org_id)` remains unchanged (org-scoped only).

New `resolve_branch_permissions(session, user_id, org_id, branch_id)`:

1. Verify user is active.
2. Verify active membership in org.
3. Verify active assignment to branch in org.
4. Resolve permissions through the existing grant chain, filtered to grants whose `branch_id` matches the requested branch (see 3.4 for the `grant.branch_id` column).

A permission that exists only as an org-scoped grant does NOT satisfy a branch-scoped requirement. No inheritance, no implicit widening — consistent with the config module's existing `NO INHERITANCE` rule.

### 3.4 Query enforcement on every read and write

Minimal schema addition: one nullable column on the existing `iam.grant` table:

```sql
ALTER TABLE iam.grant ADD COLUMN branch_id UUID NULL;

ALTER TABLE iam.grant
  ADD CONSTRAINT fk_grant_branch_org
  FOREIGN KEY (branch_id, org_id) REFERENCES org.branch(id, organization_id);

CREATE UNIQUE INDEX uq_grant_active_branch
  ON iam.grant (branch_id, role_id, membership_id)
  WHERE revoked_at IS NULL AND branch_id IS NOT NULL;

CREATE INDEX ix_grant_branch_id ON iam.grant(branch_id);
```

- Existing grants have `branch_id = NULL` and continue to work as org-scoped (zero data change).
- New branch-scoped grants have `branch_id` set; the composite FK ties them to a branch in the same org.
- `resolve_branch_permissions` joins `Grant` where `grant.branch_id = :branch_id AND grant.revoked_at IS NULL`.

Repository/query enforcement:
- Every repository method touching branch-associated tables (`config.setting_value`, `org.warehouse`, future inventory/procurement rows) accepts `branch_id` from the verified `BranchContext` — never from the caller.
- Adds `branch_id` to the WHERE clause on all reads and writes.
- Writes include `branch_id` in INSERT and validate it matches the context branch.
- Org-scoped operations (no `branch_id`) behave exactly as today.

This prevents the "change the branch_id in the query parameter" attack: a caller cannot read another branch's data because the repository filters by the context's verified branch_id, not by a client-supplied value.

### 3.5 System operations and privileged workflows

Platform authority (`PlatformContext`) is NOT branch-scoped — it is global per ADR-020 and ADR-024:
- `iam:platform.users.deactivate`/`activate` — operates on the global user across every branch
- `iam:platform.organizations.create` — creates an org, no branch context
- `iam:platform.system_config.read`/`update` — system scope, `org_id IS NULL`, `branch_id IS NULL`

Organization-wide operations (org context, no `branch_id`):
- `org:branches.create` — creates a branch in the org
- `org:warehouses.create` — creates a warehouse (requires a `branch_id` argument, but the permission itself is org-scoped: the actor may create warehouses in any branch of their org)
- `iam:memberships.grant`/`revoke` — org-scoped

Branch-scoped operations (branch context required):
- `config:branch.read`/`update` — requires verified assignment to that branch
- Future business module operations per branch

System operations never accept a client-supplied `branch_id` for authorization. Branch-scoped operations always require verified branch assignment.

### 3.6 Migration strategy

Single forward-only migration. No existing data is modified. All existing grants have `branch_id = NULL` and continue to resolve as org-scoped. No permission codes are widened — org-scoped permissions remain org-scoped; branch-scoped permissions require new branch-scoped grants.

Tested on:
- **Fresh database**: migration applies cleanly; `resolve_permissions` returns org-scoped only (no branch assignments exist); `resolve_branch_permissions` returns empty for any branch.
- **Populated database**: migration applies with existing data; all existing org-scoped grants continue to resolve identically; no branch-scoped permissions leak from org-scoped grants.

### 3.7 Cross-branch isolation test plan

**API layer** (through TestClient / HTTP):
- User assigned to branch A only: GET/POST config values for branch B → 403.
- User with org-scoped permission but no branch assignment: any branch-scoped operation → 403.
- Changing `branch_id` in the query parameter to another branch → 403.
- Nested resource: warehouse in branch B, user only in branch A → cannot read/modify.

**Application layer** (direct handler invocation, bypassing the API):
- Call `handle_set_value` with `branch_id=B` when context is branch A → `AuthorizationDeniedError`.
- Call `handle_reset_value` with a foreign `branch_id` → `AuthorizationDeniedError`.
- Direct repository call with a foreign `branch_id` → filtered out / empty result.

**Database layer**:
- Composite FK prevents `setting_value` with `(org_id, branch_id)` that does not match `org.branch`.
- Query layer filters by context branch_id; direct SQL bypassing the repository is out of scope (app-layer scoping per ADR-014).

**Concurrency**:
- Two simultaneous requests with different `branch_id`s for the same user → each isolated to its own branch.
- Branch assignment revoked mid-request → next request denies (no permission caching, per ADR-019).

## 4. Backward compatibility

- All existing `AuthorizationContext` usage unchanged (org-scoped).
- All existing grants unchanged (`branch_id` NULL).
- `resolve_permissions` unchanged.
- `PlatformContext` unchanged.
- New `BranchContext` and `require_branch_permission` are purely additive.
- No API route changes in B1–B3 (route changes come when business modules adopt branch scope).

## 5. What is NOT in scope (B1–B5)

- Business module adoption (procurement, inventory, production, sales, finance) — those adopt branch scope in their own remediation batches.
- Row-level security (RLS) — deferred per ADR-014.
- Permission caching — explicitly rejected per ADR-019.
- Platform authority branch scoping — platform remains global per ADR-020/024.

## 6. Acceptance criteria

- No user can read, modify, or infer another branch's protected data by changing a branch ID, calling an endpoint directly, or invoking an application handler.
- All existing org-scoped and platform tests continue to pass unchanged.
- Cross-branch negative tests pass at API, application, and database layers.
- Migration passes on fresh and populated databases without widening existing authority.
