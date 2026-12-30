# Open Issues

References P0.1 R-xx and P0.3 DB-R-xx by ID. Does not restate risk content.

## Inherited, canonical IDs

R-01 to R-22, P0.1, and DB-R-02 to DB-R-17, P0.3. All remain open unless noted.

## ADRs awaiting acceptance or proof

- ADR-016 Platform observability and web kernel, PROPOSED. Owner acceptance required.
- ADR-009 and DB-009 locking, Proposed; concurrency proof suite executed in CI
  run `51025806405` on `4746ef7` (75 concurrency tests passed, 0 skipped;
  least-privilege runtime role). P3.2 coverage in
  `backend/tests/concurrency/test_procurement_weighbridge_concurrency.py`:
  duplicate active vehicle, duplicate active ticket entry, same-role
  measurement conflict, concurrent finalization, reweigh vs finalization,
  void vs finalization, departure vs finalization, idempotency key conflict,
  unique numbering, transaction rollback, referential integrity, decimal
  persistence. PostgreSQL evidence is CI-authoritative; local Termux has no
  PostgreSQL.
- ADR-P0F1-001 uuid6 for UUIDv7, Proposed, dependency verification incomplete.
  Note: Python 3.14 provides stdlib uuid.uuid7, reconsider uuid6 once 3.14 is baseline.
- ADR-017 Supported Python runtime range, ACCEPTED on 2026-12-03.
  ADR-002 remains the historical 3.12 baseline, ADR-017 widens the supported range.

## Environment, new, from probe on 2026-12-03

- ENV-01 PostgreSQL not installed locally. DB tests cannot run until installed.
- ENV-02 libpq missing. Required by pure-Python psycopg. Provided by postgresql package.
- ENV-03 Rust missing. May be needed to build pydantic-core if no wheel matches.
- ENV-04 requirements.lock not generated. CI falls back to pyproject install until created.
- ENV-05 Termux PostgreSQL major version unknown. Must be 17 per DB-001.

## Documentation remediation register, DOC-xx

- DOC-01 .gitignore previously ignored *.sh, blocking approved scripts/*.sh. Fixed in P1.1.
- DOC-02 Stale PG 16 fallback or pin pending text in P0.3/19 row 2, P0.3/17 line 6,
  P0.4/01 row 4, P0.2/01. Patch to PostgreSQL 17 mandatory, DB-001 Accepted.
- DOC-03 P0.3/17 ADR-DB-001 status language and fallback 16 risk line. Replace with
  PG17-mandatory wording, remove 16 fallback.
- DOC-04 P0.F.2/MANIFEST.txt missing 07 and 09 entries, numbering gap, no 00-INDEX.
  Regenerate manifest and add index.
- DOC-05 P0.F.3 has no MANIFEST.txt, no index, and is not linked from phase indexes or the
  authority chain, P0.F1/08. Add manifest and cross-references.
- DOC-06 P0.F.2/07 verification report lists Checks failed 3 with all checklist boxes
  unchecked and uses absolute machine paths. Make paths repo-relative, enumerate the 3
  failures, and mark verified boxes.
- DOC-07 remediate_packyoricebag.py is single-use, patch_pg_stat requires a heading that no
  longer exists, so re-running aborts. It also lives at repo root, should be scripts/, and is
  git-ignored. Guard to accept both headings, relocate to scripts/, or archive after closure.
- DOC-08 The packed snapshot shows broken string literals in remediate_packyoricebag.py.
  Verify the real file compiles with python -m py_compile.
- DOC-09 P0.2 D7 platform allowlist has no observability, web, health, or config entries.
  Addressed by ADR-016, Proposed. Amend D7 allowlist on acceptance.
- DOC-10 P0.2 D2 tree vs P0.F F-01 canonical tree differ. Add an explicit superseded by
  P0.F F-01 banner in P0.2 D2.
- DOC-11 P0.4 D4 lists tests/security, tests/perf, tests/vectors not present in P0.2 D2.
  Reconcile to the P0.F F-01 canonical tree.
- DOC-12 P0.F.2/05 inventory says P0.F.1 ABSENT and P0.F.2 1 md files, but the snapshot
  shows P0.F1 with 8 docs and P0.F.2 with 8. Regenerate the inventory.
- DOC-13 P0.F.2/02 Remaining occurrences is a stale scan snapshot that no longer matches
  the current files. Regenerate or mark as historical output.
- DOC-14 docs/adr founding ADRs not yet copied or promoted, G-02 partial. Only ADR-016 and
  ADR-017 live here. Complete the copy-with-supersession-note promotion from P0.1/adr.
- DOC-15 P0.1 index references file 14 as adr/ADR-001 to ADR-015 but there is no 14-*.md.
  Add a note explaining the intentional numbering gap.

## Packaging and supply chain

- PKG-01 Package and import name pyrb still unconfirmed, P0.2 D15 row 2, P0.F/04 item 1.
- PKG-02 uuid6 not added, platform/ids.py deferred until ADR-P0F1-001 accepted.

## P1.2 prerequisite gate, 2026-12-03

- P12G-01 P1.1 authentication and sessions absent (agreed P1 list). P1.2 halted.
  Correction P1.1c specified, pending owner approval D-01.
- P12G-02 D-02 pending: permission string format. Approved P0.2 D7/D8 uses module:action.
  P1.2 prompt examples use module.resource.action. Proposal: module:resource.action.
- P12G-03 D-03 pending: org-scoped grants before org module exists. Proposal:
  iam.membership.org_id UUID NOT NULL without FK; FK added in P1.3 expand-contract;
  branch grants deferred to P1.3.
- P12G-04 D-04 pending: UUIDv7 mechanism. Proposal: platform/ids.py uses stdlib uuid7
  where available plus RFC 9562 fallback for 3.12 CI; no uuid6 dependency until the nine
  P0.F.2/03 verification items are evidenced. ADR-018 Proposed.
- DOC-16 P1 numbering drift: executed P1.1 was repository bootstrap; agreed P1.1 is
  authentication and sessions. STATUS now records P1.1c as the completion correction.

## P1.1c authentication and sessions, 2026-12-03

- P11C-01 Route-owned commits: login/logout routes commit directly. Documented P1.1c pattern
  (routes act as command handlers) until dedicated command handlers exist. Revisit in P1.2.
- P11C-02 Sliding idle expiry is persisted only on state-changing requests. Read-only requests
  do not extend idle expiry. Acceptable for P1.1c; revisit if UX requires read-activity extension.
- P11C-03 cookie_secure defaults to false for local http development and is forced true in
  production by the Settings guard. Verify deploy sets PYRB_APP__ENVIRONMENT=production.
- P11C-04 Rate limiting and lockout/backoff on auth endpoints: IMPLEMENTED (P1.1c batch 3).
  In-process token bucket on /api/v1/auth/login (per client IP) plus DB-backed lockout
  (failed_login_count, locked_until on iam.user). Timing-equalized against account
  enumeration. NOTE: behind a reverse proxy, real-IP forwarding must be configured in
  deployment for per-client limiting to be effective.
- P11C-05 Test DB accumulates fixture users across runs (uuid identities avoid collisions).
  Reset or truncate the test DB periodically between full runs.

## P1.2 authorization, batch 4

- P12-01 FIXED: ruff F821 EscalationDeniedError undefined in application/authorization.py.
  Root cause: missing import in batch 3. Pure policy moved to domain/authorization.py.
- P12-02 FIXED: api layer imported infrastructure repositories. Reads now go through
  application/queries.py and application/dto.py.
- P12-03 FIXED: _role_response(role: object) would have failed mypy. Typed DTOs replace it.
- P12-04 FIXED: no path to a first administrator. bootstrap_organization_admin added.
- P12-05 OPEN: command handlers still return ORM objects; routes pass them to application
  converters. Full DTO-only command returns is a later refinement.
- P12-06 OPEN: membership.org_id and grant.org_id have no FK until P1.3 (ADR-019).
- P12-07 OPEN: branch-scoped grants deferred to P1.3.
- P12-08 OPEN: no permission cache by design; revisit only with measured evidence.
- P12-09 TOOLING: ruff is a Termux binary. scripts/check.sh calls ruff directly.

- P11C-06 FIXED. SessionRepository.revoke used a bulk UPDATE, which under
  expire_on_commit=False left the ORM identity map stale, so validate_session could
  accept a just-revoked session inside the same Session. Replaced with a locked
  SELECT (populate_existing) plus ORM mutation, matching GrantRepository.revoke.
  Regression tests: test_revocation_is_visible_before_commit and
  test_second_logout_preserves_first_revocation_instant.
- P11C-07 OPEN — SUPERSEDED by the FIXED entry below. validate_session revokes an
  expired session but read-only requests never commit, so that revoked_at write is
  discarded. Expiry is recomputed from timestamps on every request, so behaviour is
  correct; the persisted flag is cosmetic. Revisit when a command handler owns
  read-path session maintenance.
- P11C-08 OPEN — SUPERSEDED by the FIXED entry below. RoleRepository.replace_permissions
  still uses a Core DELETE. No RolePermission ORM objects are loaded on that path
  today, so no staleness is observed. Audit before adding any caller that loads
  those rows.

- P11C-07 FIXED. Read-only requests discarded expiry-driven session revocation because
  no command handler committed. Added application/commands/session.py, which owns that
  single write and commits only on the expiry path. Successful state-changing validation
  still leaves the commit to the route command handler (P0.1 rule 22).
  Regression: tests/integration/iam/test_session_read_maintenance.py.
- P11C-08 FIXED. RoleRepository.replace_permissions used a Core DELETE, bypassing the
  identity map. Now loads rows, deletes them via the ORM, flushes, then inserts. The
  flush is required because autoflush=False would otherwise emit INSERTs before DELETEs
  and violate uq_role_permission_role_perm when a permission is retained.
  Regression: tests/integration/iam/test_role_permission_replace.py.
- P11C-09 OPEN. If require_permission denies a state-changing request after
  require_authenticated succeeded, the sliding-expiry update is not committed.
  Accepted: idle expiry extends only on successful writes.

## P1.2 independent-audit remediation (R1..R10)

- P12R-01 R1 FIXED (boundary). handle_set_user_active now locks the target user and
  requires an iam.membership row in the actor organization before any mutation.
  Unrelated targets raise iam.user_not_found, which also avoids existence leakage.
  Enforcement layer: APPLICATION command, not the API route.
- P12R-01a DECISION REQUIRED (D-A). iam.user is global, so deactivating a user who also
  belongs to another organization removes that organization access too. Options:
  accept global effect, restrict to single-membership targets, or introduce
  membership-scoped suspension. Current behaviour: global effect, explicitly declared.
- P12R-02 R2 FIXED. Deactivation revokes every unrevoked session in the same transaction
  via SessionRepository.revoke_all_for_user. Reactivation cannot resurrect old sessions.
  Regression: test_deactivation_revokes_sessions_and_reactivation_does_not_revive_them,
  test_deactivation_rollback_leaves_user_and_sessions_untouched.
- P12R-09 R9 FIXED. update_last_seen locks and refreshes the row, then advances only when
  the incoming timestamp is strictly newer. Idle expiry derives from the authoritative
  stored value. Regression includes a barrier-synchronized concurrent test.
- P12R-STATUS Batch 1 authored by the agent. NOT EXECUTED: the agent has no shell,
  no PostgreSQL, and no Git access. No claim of passing tests is made.

- P12R-03 R3 FIXED (authored, NOT EXECUTED by the agent). Failed-login accounting was a
  read-modify-write on an ORM object loaded BEFORE Argon2, with no row lock, so concurrent
  failures lost increments and the lockout decision used stale state. AuthService.login now
  hashes with no lock held, then takes SELECT ... FOR UPDATE on iam.user with
  populate_existing and performs the active-lock check, expired-lock reset, increment,
  threshold comparison, active check and success reset inside that one critical section.
  Enforcement layer: PostgreSQL row lock plus application decision inside the lock.
  Regression: backend/tests/concurrency/test_scenario_r3_failed_login.py (5 barrier-synchronized
  tests with exact counter assertions) and
  backend/tests/integration/iam/test_lockout_rollback.py (1 rollback test).
  CI gained a dedicated concurrency step.
- P12R-03a POLICY RECORDED. A locked account does NOT increment the counter, so hammering a
  locked account cannot extend its lockout. An expired lock grants a fresh window. A
  successful login clears the counter. Concurrent success/failure is order-independent:
  the stored counter reflects the last committed transition.
- P12R-03b LOCK ORDER RECORDED. Canonical order is iam.user BEFORE iam.session, shared by
  AuthService.login and handle_set_user_active. validate_session reads iam.user without a
  lock, so no lock cycle exists between the authentication and administration paths.

## P1.2 owner decisions, 2026-12-04 (see docs/project/P1.2-DECISIONS.md)

- P12-DECISIONS D-R4, D-R5, D-A, D-C recorded. ADR-020 and ADR-021 issued.
  ADR-019 carries a supersession note; its Accepted status is unchanged.
- P12R-01 REOPENED / NON-COMPLIANT. The earlier boundary fix allowed an organization
  administrator to deactivate a global iam.user. D-A forbids this. Rework required.
- P12R-01a RESOLVED by owner decision D-A. Global account control is platform-only.
  Organization administrators administer membership only.
- P12R-05 POLICY SET by ADR-021. Membership revocation cascades to its grants;
  reactivation restores nothing; fresh assignment must be authorized.
- P12R-04 POLICY SET by D-R4. Assignment and revocation are separate capabilities,
  enforced in the application layer by diffing old and new permission sets.
- P12R-06 DOWNGRADED to MITIGATED. Migration 0003 is merged and pushed at 0d70380, so
  DB-011 and P0.2 D13 forbid editing it. Determinism will be enforced by a frozen
  catalogue contract test plus an idempotent migration 0004, not by rewriting history.
  Residual risk: 0003 replay still reads the runtime catalogue; CI blocks drift.
- P12R-10 IN PROGRESS. STATUS and HANDOFF reconciled to actual state. Duplicate
  P11C-07 / P11C-08 entries remain and are scheduled for the R10 batch.

- P12R-01 REWORK APPLIED. users.py handle_set_user_active removed (D-A). Global account
  lifecycle is platform-only via commands/platform_users.py. Verified by Batch 3 state check.
- P12R-04 FIXED. Role-permission assignment and revocation are separately authorized.
  handle_replace_role_permissions computes added/removed sets and requires
  iam:roles.permissions.assign and/or iam:roles.permissions.revoke accordingly, enforcing
  the check in the application layer before any write. The PUT route now uses
  require_any_permission(assign, revoke) so a revoke-only principal is not blocked at the
  edge. Regression: tests/integration/iam/test_role_permission_split.py.
- P12R-04a RESIDUAL. handle_create_role still seeds permissions under ROLES_CREATE without a
  separate ASSIGN capability check. Flagged for a follow-up decision; not silently changed.
- P12R-05 FIXED. Membership revocation cascades to its grants in the same transaction
  (ADR-021). Reactivation restores the membership only, never the revoked grants; fresh role
  assignment must be re-authorized. Grant rows are soft-retained, not deleted.
  Regression: tests/integration/iam/test_membership_grant_lifecycle.py.

## P1.5 fiscal periods and system configuration

- P15-01 OPEN. ADR-022 (fiscal model) and ADR-023 (system configuration) are PROPOSED.
  D1-D14 were declared by the agent and implemented under those declarations; the owner
  approved proceeding but did not individually ratify them. Ratification required
  before P2 depends on this foundation. See docs/project/P1.5-DECISIONS.md.
- P15-02 OPEN — ARCHITECTURE DRIFT. `modules/fiscal/` and `modules/config/` are NOT in
  the approved P0.2 D2/D4 fourteen-module tree. ADR-022 decision 12 and ADR-023
  decision 10 record the rationale. Owner must ratify or relocate.
- P15-03 OPEN — ARCHITECTURE DRIFT. Fiscal-year overlap prevention uses
  `pg_advisory_xact_lock` instead of a row lock, deviating from ADR-009. Justification:
  the parent organization row lives in another module's schema. ADR-022 decision 5.
- P15-04 OPEN — PROVISIONAL VALUE AGAINST BRIEF. `org.locale` defaults to "en-PK",
  a Pakistani assumption the P1.5 brief forbids hardcoding globally. Owner must
  ratify or change to a neutral default. ADR-023.
- P15-05 OPEN — PROVISIONAL VALUE. `org.default_currency` accepts only seven codes
  (PKR, USD, EUR, GBP, AED, INR, CNY). This is a provisional constraint, not
  authoritative ISO 4217 validation.
- P15-06 OPEN — UNTESTED PATHS. Three code paths added during the Batch 4 remediation
  have no regression test: ConfigBranchNotInOrganizationError translation,
  handle_set_system_value, and GET /api/v1/config/effective.
- P15-07 OPEN — VERIFICATION GAP. No PostgreSQL 17 execution evidence captured in the
  authoring session for fiscal integration (10) / concurrency (4), config integration
  (9), P1.4 audit db/concurrency, or migrations 0011-0014. CI is authoritative.
- P15-08 OPEN — DECLARED ODDITY. System-config permissions use the `iam:platform.`
  prefix (`iam:platform.system_config.*`) because ADR-020's is_platform_code()
  recognizes only that prefix. Reuses enforced machinery; naming is misleading.
- P15-09 OPEN — PRE-CLOSE VALIDATORS. Zero pre-close validators are registered.
  Closing records `pre_close_validators: []`. Future accounting/operational modules
  MUST register validators; no reconciliation success is currently claimed.
- P15-10 OPEN — SUPERSEDED by Batch L P1R-L4 CLOSED. The claim that org API routes
  bypass the central RFC 9457 handler was FALSE: Starlette dispatches HTTPException to
  the shared handler. The real defect was domain-code loss, fixed by Batch K. This
  OPEN entry remains as historical record; the Batch L entry is authoritative.
- P15-11 OPEN — SUPERSEDED by Batch L P1R-L5 CLOSED. AuditEvent ORM category CHECK
  constraint exists via migration 0017 (ck_audit_event_category) and batch D; the
  historical omission was fixed before P1.5 authoring. This OPEN entry remains as
  historical record; the Batch L entry is authoritative.
- P15-12 OPEN — DECLARED LIMITATION. org, fiscal, and config command handlers return
  ORM objects; routes convert via application queries. Keeps infrastructure out of
  routes but leaks ORM types upward. Full DTO-only returns is a later refinement.
- P15-13 OPEN — SUPERSEDED by Batch L P1R-L6 CLOSED and Finding 3 threshold-crossing
  semantics. `auth.account.locked` IS defined in the catalogue and IS emitted by
  `commands/auth.py` when `AccountLockedError` is raised; the lockout now fires only at
  threshold crossing (Finding 3). This OPEN entry remains as historical record; the
  Batch L entry and Finding 3 remediation are authoritative.
- P15-14 OPEN — AUDIT POLICY. Audit-query access is deliberately NOT audited in P1.4
  to remove recursion risk. Revisit if audit-read access itself must be traceable.

- P15-15 FIXED (found by CI). config handle_set_value / handle_reset_value wrote to the
  CALLER-SUPPLIED org_id rather than the authenticated context.org_id. The HTTP route
  passed org_ctx.org_id so the API path was safe, but a direct command invocation could
  write across tenants — the P1.2-R1 pattern. Both commands now raise
  AuthorizationDeniedError when org_id != context.org_id. Regression:
  test_command_rejects_write_under_a_foreign_organization,
  test_reset_rejects_a_foreign_organization.
- P15-16 FIXED (found by CI). Fiscal and config integration/concurrency fixtures used
  bare uuid7() actor IDs while audit.event.actor_user_id and
  config.setting_value.updated_by_id carry real FKs to iam.user. Fixtures now create
  real user rows. Same class of defect as the earlier fk_membership_organization failure.

- P15-17 FIXED (found by CI). Audit redaction treats a field named "key" as secret
  material. Config audit metadata used "key" for the SETTING IDENTIFIER, so every
  config audit event stored "[REDACTED]" and an investigator could not tell which
  setting changed. Violated P1.4 section 9 (redaction must not corrupt non-sensitive
  evidence). Metadata field renamed to "setting_key". The redactor itself is UNCHANGED:
  a field genuinely named "key" is still redacted. Regressions:
  test_bare_key_field_is_still_redacted, test_setting_key_identifier_is_preserved.
- P15-18 FIXED (found by CI). AuditRecorder.record() called session.flush(), emitting
  pending business INSERTs before the command handler's try/except IntegrityError
  block. Unique/check violations therefore escaped as raw IntegrityError instead of
  the module's domain error. SYSTEMIC across iam, org, fiscal, config create commands;
  only fiscal had a duplicate-key test, so the rest were latent. record() now stages
  only; all constraint decisions land at the command's single commit. The P1.4
  fail-closed assertion moved to the commit boundary (invariant unchanged, stronger).
  Regressions: test_duplicate_year_label_is_rejected,
  test_duplicate_branch_code_is_translated_to_domain_error.

## Phase 1 comprehensive remediation (owner decisions 2026-12-07)

- DECISIONS RATIFIED. D1(b) platform authority decoupled from membership lifecycle;
  D2(b) branch scoping formally deferred with downstream restrictions; D3 implement
  runtime DB role separation but report it as unverified by the authoring agent;
  D4 org.locale default moves to a neutral value in Batch F.
- P1R-A2 FIXED (authored, NOT EXECUTED by the agent). Organization administrators could
  revoke platform role grants and cascade them away via membership revocation.
  Enforcement now at three layers: resolver ignores Membership.is_active for platform
  authority; grant commands reject is_platform roles; the membership cascade uses
  list_organization_grants which excludes platform roles at the persistence boundary.
  Platform revocation requires iam:platform.roles.revoke (migration 0015).
  Regression: tests/integration/iam/test_platform_authority_protection.py (6 tests).
- P1R-A2a RESIDUAL. Platform grants still physically reference a membership row, but
  are logically independent of its lifecycle. Full schema decoupling deferred.
- P1R-A2b RESIDUAL. Platform role grants are created only by the bootstrap CLI; no
  platform grant-creation API exists. Deliberate least-privilege choice.

- P1R-B1 FIXED (authored, NOT EXECUTED by the agent). validate_session decided
  validity on an UNLOCKED read, then called update_last_seen which locked and
  refreshed the row but only compared last_seen_at. A revocation committed in
  between was refreshed into the identity map and ignored. update_last_seen now
  returns the authoritative locked row; validate_session re-checks revoked_at and
  expiry on THAT row. Regressions: test_logout_committing_before_the_lock_rejects_
  the_delayed_request, test_update_last_seen_cannot_revive_a_revoked_session.
- P1R-B2 FIXED (authored, NOT EXECUTED). Declared canonical order iam.user BEFORE
  iam.session was violated by handle_logout and by any audited command running
  after require_authenticated: the session lock was taken first and the audit
  foreign key then required a KEY SHARE on iam.user, while platform deactivation
  held user FOR UPDATE and waited for the session. Both paths now take
  FOR KEY SHARE on iam.user first. KEY SHARE is self-compatible so concurrent
  validations do not serialise. Regression: test_deactivation_and_logout_do_not_deadlock.
  NOTE: the deadlock was structurally confirmed by inspection but never observed
  before the fix; the regression is the first execution evidence.

- P1R-B3 FIXED (authored, NOT EXECUTED by the agent). _target_membership and
  handle_revoke_membership used an UNLOCKED membership read. A role grant committing
  between the revocation's grant enumeration and its commit left an unrevoked grant on
  an inactive membership; reactivation then made that role effective again. Both paths
  now take MembershipRepository.get_for_update and re-check is_active after the lock;
  the cascade enumerates AFTER the lock. Regressions:
  test_b3_grant_after_revocation_commit_is_rejected,
  test_b3_revocation_cascades_a_grant_committed_before_it.
- P1R-B4 FIXED (authored, NOT EXECUTED). _editable_role read the role with no lock, so
  the assign/revoke diff could be computed against a stale permission set. An actor
  holding ASSIGN but not REVOKE could remove a concurrently added permission.
  _editable_role now takes FOR UPDATE held through diff, authorization, replacement and
  commit; grant paths take FOR SHARE for a stable permission snapshot. Regressions:
  test_b4_assign_only_cannot_remove_a_concurrent_addition,
  test_b4_concurrent_replacements_do_not_interleave,
  test_b4_grant_snapshot_blocks_concurrent_replacement.
- P1R-B5 PARTIAL. Remaining concurrency-sensitive paths reviewed: platform account
  lifecycle (already FOR UPDATE user then ordered sessions), fiscal year/period
  (advisory + FOR UPDATE), config version updates (FOR UPDATE + optimistic version),
  audit append (no ordering invariant). Org branch/warehouse lifecycle races are NOT
  addressed here; they are coupled to the lifecycle-integrity findings in Batch C.
- P1R-B5a OBSERVATION (deferred to Batch D). handle_revoke_membership is not idempotent:
  revoking an already-inactive membership emits a second iam.membership.revoked audit
  event, overstating history. Fiscal close/reopen already treat no-ops as silent.
  Recorded rather than silently changed, because it alters ADR-021 command semantics.

## Batch C organization lifecycle and branch-scope deferral

- P1R-C1 FIXED (authored, NOT EXECUTED by the agent). Branch-level authorization is
  formally deferred by ADR-025. Phase 1 org administration is organization-wide.
  Branch-sensitive business modules are BLOCKED until branch grants, branch-aware
  context, and cross-branch negative tests exist.
- P1R-C2 FIXED (authored, NOT EXECUTED). Org lifecycle statuses are constrained to
  active/inactive. Inactive org rejects new/activated branches and warehouses.
  Inactive branch rejects new/activated warehouses. Branch deactivation is blocked
  while active warehouses exist. Migration 0016 adds CHECK constraints and lifecycle
  triggers. Regression: tests/integration/org/test_lifecycle_integrity.py.
- P1R-C3 FIXED (authored, NOT EXECUTED). Branch deactivation vs warehouse creation
  serializes through canonical organization -> branch -> warehouse locking.
  Regression: tests/concurrency/test_org_lifecycle_concurrency.py (both orderings).
- P1R-C4 DOCUMENTED. ADR-024 created to remove Batch A2 documentation drift: platform
  authority is independent of organization membership lifecycle.
- P1R-C5 RESIDUAL. Organization status mutation/provisioning is not exposed as a
  complete operator path yet. Batch E must implement reproducible organization
  provisioning and status administration.
- P1R-C6 RESIDUAL. Org missing-resource paths still raise LookupError for compatibility
  with earlier tests. Batch K must align the full RFC 9457 error contract.

- P1R-C7 FIXED (found by CI). Batch C added command-level capability re-checks to org
  commands. Three pre-existing tests built AuthorizationContext with an EMPTY permission
  set because only the API route enforced capability when they were written, so they
  failed with AuthorizationDeniedError before reaching the behaviour under test.
  Fixtures now carry the organization-administration capabilities; assertions are
  UNCHANGED (LookupError for cross-tenant, GrantConflictError for duplicate code).
  The capability checks were NOT removed. New negative regressions prove the invariant
  the old fixtures silently assumed:
  tests/integration/org/test_command_authorization.py (4 tests).

## Batch D audit subsystem

- P1R-D1 FIXED (authored, NOT EXECUTED by the agent). org branch/warehouse create/
  deactivate/activate, role update/deactivate, and bootstrap emitted no audit events;
  auth.account.locked was declared but never raised. AccountLockedError (subclass of
  AuthenticationError, HTTP contract unchanged) now signals a NEW lock and the login
  handler records the event. Idempotent no-ops record nothing.
- P1R-D2 FIXED (authored, NOT EXECUTED). Platform events (org_id NULL) were
  unreachable. list_platform_events / get_platform_event return ONLY null-org events;
  the org path returns ONLY tenant events. Neither is a superset of the other.
  New route /api/v1/audit/platform/events requires iam:platform.audit.read.
- P1R-D3 PARTIALLY FIXED. TRUNCATE now blocked by a statement trigger; both audit
  triggers are ENABLE ALWAYS. scripts/provision-audit-privileges.sql defines the
  runtime grant set, and test_audit_privileges.py proves denial under a non-superuser
  probe role. RESIDUAL: the CI application itself still connects as a superuser;
  running the app under a least-privilege role is Batch J (J2).
- P1R-D4 FIXED (authored, NOT EXECUTED). Raw login_identity was persisted. Redaction
  now treats login_identity/email as sensitive; call sites store identity_digest.
  LIMITATION: unsalted SHA-256 of a low-entropy identifier is dictionary-attackable;
  recorded rather than hidden. Two prior tests asserting raw-identity preservation
  were INVERTED to assert redaction (policy change, not weakening).
- P1R-D5 FIXED (authored, NOT EXECUTED). severity CHECK was claimed but absent, and
  ORM declared no audit CHECKs. Migration 0017 renames constraints to ck_event_* so
  ORM metadata and schema agree, and adds severity, schema_version and
  actor-consistency checks. Historical migrations were NOT edited.
- P1R-D6 FIXED (authored, NOT EXECUTED). Migration 0017 downgrade used invalid
  PostgreSQL syntax DISABLE ALWAYS TRIGGER. PostgreSQL supports ENABLE ALWAYS TRIGGER
  but not DISABLE ALWAYS TRIGGER. Downgrade now restores the pre-existing immutable
  trigger with ENABLE TRIGGER and simply drops the 0017-introduced no-truncate trigger.

## Batch E organization provisioning

- P1R-E1 FIXED (authored, NOT EXECUTED by the agent). No path previously created an
organization, so fresh installation was stuck: bootstrap required an existing org_id.
handle_provision_organization now creates org + initial admin atomically (platform-only,
iam:platform.organizations.create, migration 0018). bootstrap_installation covers fresh
install. Orphaned organizations are impossible by construction. Regressions in
tests/integration/org/test_provisioning.py.
- P1R-E2 RESIDUAL. Provisioning requires the org_admin system role to exist; it is created
by the bootstrap CLI during fresh install. API provisioning before bootstrap is rejected
with a clear error rather than silently inventing roles.

## Batch F configuration correctness

- P1R-F1 FIXED (authored, NOT EXECUTED). Branch writes required BOTH
  ORG_CONFIG_UPDATE (route) and BRANCH_CONFIG_UPDATE (command). One policy module
  is now shared: the edge uses require_any_permission, the application layer
  enforces the scope-specific capability. Regression:
  test_branch_write_needs_only_branch_capability.
- P1R-F2 FIXED (authored, NOT EXECUTED). BRANCH_CONFIG_READ was decorative.
  Authorized read services now enforce it. NO INHERITANCE: organization
  capabilities do not confer branch capabilities (ADR-025). Regressions:
  test_branch_read_capability_is_enforced,
  test_org_capability_does_not_confer_branch_capability.
- P1R-F3 FIXED (authored, NOT EXECUTED). Timezone and locale were generic strings.
  Timezone is validated against IANA via zoneinfo; tzdata is now a declared
  dependency for cross-platform determinism. Locale is validated for RFC 5646
  WELL-FORMEDNESS with canonical case normalization.
- P1R-F3a LIMITATION. Locale validation does NOT verify IANA registry membership;
  "zz-ZZ" is accepted. Recorded, not hidden. test_registry_membership_is_not_claimed
  pins this honestly.
- P15-04 RESOLVED. org.locale default changed from "en-PK" to neutral "en".
- P1R-F4 FIXED (authored, NOT EXECUTED). An invalid or foreign branch_id silently
  widened into org/system/default. Resolution and writes now reject it via the org
  query facade, preserving ADR-023's no-cross-module-table-read rule. Inactive
  branches reject writes but remain readable. Regressions:
  test_foreign_and_unknown_branch_do_not_widen_scope,
  test_inactive_branch_rejects_writes_but_stays_readable.
- P15-06 CLOSED (authored, NOT EXECUTED). The three untested paths now have
  regressions: test_branch_fk_violation_has_its_own_error,
  test_system_scope_command_writes_and_versions,
  test_effective_listing_omits_unset_and_is_authorized.

- P1R-H4a FIXED (authored, NOT EXECUTED by the agent). The first 0020 assumed config
  CHECK constraints were named ck_config_setting_value_* and attempted unconditional
  RENAME CONSTRAINT operations. CI proved those constraints do not exist under that
  name. Because PostgreSQL transactional DDL rolled back the failed 0020, the new
  migration was corrected before application. 0020 now adds role FK/scope safely and
  renames legacy config CHECK prefixes only when present.

## Batch J CI/CD, reproducibility, privilege verification

- P1R-J2 FIXED (authored, NOT EXECUTED by the agent). CI previously ran the app,
  integration, and concurrency suites as the PostgreSQL SUPERUSER, so the
  append-only audit guarantee was never proven for the real runtime path.
  scripts/provision_ci_roles.py now creates non-superuser pyrb_app / pyrb_report;
  integration and concurrency run as pyrb_app; scripts/assert_least_privilege.py
  proves the running role is non-superuser, does not own audit.event, and is
  denied UPDATE/DELETE/TRUNCATE with SQLSTATE 42501.
  test_audit_privileges.py uses a new privileged_engine fixture because CREATE
  ROLE requires the owner; it is NOT skipped and NOT weakened.
- P1R-J3a FIXED (authored). Duplicate "migrate the test database" step removed.
- P1R-J3b FIXED (authored). scripts/assert_test_coverage.py is a final blocking
  gate: it collects node ids per mandatory marker (unit, architecture,
  integration, db, concurrency), compares them against the junit reports, and
  fails on any unexecuted test, skip, xfail, failure or error. A pipeline that
  silently deselects a mandatory category can no longer report green.
- P1R-J3c FIXED (authored). Workflow declares permissions: contents: read.
- P1R-J3e PARTIALLY FIXED (authored). tests/integration/test_openapi_contract.py
  enforces typed success responses, declared path parameters, unique operationIds,
  and publication of the Batch D/K schemas. The full OpenAPI document is exported
  as a CI artifact. RESIDUAL: byte-level client-drift diffing is deferred until a
  generated client exists; there is no baseline to diff today.
- P1R-J1 OPEN — REQUIRES OWNER ACTION. requirements.lock is still absent. The
  remediation agent cannot resolve packages from PyPI, and a lock compiled on
  Python 3.14 may pin releases incompatible with the 3.12 CI leg. Run
  `bash scripts/generate-requirements-lock.sh` UNDER PYTHON 3.12 and commit the
  result. The generator now refuses to run on any other interpreter. Until then
  CI emits an explicit ENV-04 warning instead of silently pretending reproducibility.
- P1R-J3d OPEN — REQUIRES OWNER ACTION. Actions are pinned to major tags, not
  commit SHAs. Resolving real SHAs needs network access; inventing them would
  break the workflow. Pin actions/checkout, actions/setup-python and
  actions/upload-artifact to verified SHAs before release.

## Batch L documentation reconciliation

- P1R-L1 CLOSED. P15-01, P15-02 (ADR-022/023 ratification and module placement)
  resolved by ADR-026 under the standing owner remediation directive.
- P1R-L2 CLOSED. P15-04 (org.locale en-PK) resolved by Batch F; default is en.
- P1R-L3 CLOSED. P15-06 (three untested config paths) covered by Batch F.
- P1R-L4 CLOSED. P15-10 corrected: the claim that HTTPException bypasses the
  central handler was FALSE. Starlette dispatches it. The real defect was domain
  code loss, fixed by Batch K.
- P1R-L5 CLOSED. P15-11 (audit ORM missing CHECKs) fixed by Batch D / migration 0017.
- P1R-L6 CLOSED. P15-13 (auth.account.locked never emitted) fixed by Batch D.
- P1R-L7 CLOSED. P12-06 membership FK added by 0007; iam.role.org_id FK by 0020.
  grant.org_id is transitively bound by its composite FK to membership.
- P1R-L8 DOCUMENTED. STATUS, HANDOFF, CHANGELOG, ADR register and the four module
  READMEs reconciled. P1-FOUNDATION-ASSESSMENT marked superseded, kept as history.
  An architecture test now fails if STATUS omits the current migration head or
  the ADR register omits an ADR file, so this drift cannot silently return.
- P1R-L9 OPEN — OWNER DECISION. GET /api/v1/config/keys has no authentication
  dependency. It exposes registered key NAMES only, never values. Confirm this
  is intended, or require config:organization.read.
- P1R-L10 CLOSED — RESOLVED BY FINDING 7 (2026-12-19). Duplicate historical entries
  reconciled in place above: P11C-07/P11C-08 and P15-10/P15-11/P15-13 each carry an
  explicit "SUPERSEDED by" note; the FIXED/Batch L entry is authoritative for each.
  The append-only record is unchanged; stale OPEN entries are marked rather than
  deleted.
- P1R-B5a STILL OPEN. handle_revoke_membership is not idempotent: revoking an
  already-inactive membership emits a second audit event. Deferred from Batch D;
  changing it alters ADR-021 command semantics and needs an owner decision.

## Batch M whole-system adversarial audit

- P1R-M1 FIXED. Audit action identifiers had TWO sources of truth: config declared
  config.value.updated / config.value.reset as module-local literals, so the central
  catalogue was not authoritative. Both now live in the catalogue; the module names
  are aliases. Gate: tests/architecture/test_audit_actions.py, including a
  non-vacuity self-check that pins the argparse false positive.
- P1R-M2 FIXED. No gate enforced error-code uniqueness. Batch F shipped a SECOND
  ConfigInvalidValueError in a different module; pytest.raises compares classes, so
  the duplicate silently broke every test asserting the original.
  Gate: tests/architecture/test_error_taxonomy.py.
- P1R-M3 FIXED. No gate distinguished an accidentally-public endpoint from a
  deliberately-public one. Gate: tests/architecture/test_route_authorization.py
  with an explicit allowlist stating WHY each entry is public.
- P1R-M4 FIXED. Tenant isolation was only ever tested one module at a time.
  tests/integration/test_cross_module_adversarial.py attacks org, fiscal and config
  with ONE foreign fully-privileged context and asserts no effect on the victim.
- P1R-M5 FIXED. Per-module tests asserted audit COUNTS, never attribution across a
  cross-module sequence. tests/integration/test_audit_attribution_sweep.py proves
  each event carries the correct actor and organization.
- P1R-M6 FIXED. CSRF wiring was never proven for a downstream mutating route.
  tests/integration/test_csrf_sweep.py proves a mutation without a token is rejected
  with iam.csrf_invalid.
- P1R-M7 FIXED. scripts/assert_test_coverage.py could report success on a FAILED
  collection: collected(None) ignored returncode and returned an empty set, making
  the orphan check vacuous. Collection failure now aborts, and an empty collection
  aborts for every marker including the unfiltered one.
- P1R-M8 DOCUMENTED. Six module docstrings and the getting-started guide stated the
  OPPOSITE of implemented behaviour (resolver fallback, session lock order, platform
  membership gate, org LookupError, zero revisions, no business logic). Corrected.
  P1.5-DECISIONS marked superseded.

## P1R-2 closure (applied 2026-12-10; execution evidence pending owner CI)
- P12R-04a CLOSED (authored). handle_create_role requires ASSIGN for initial
  permissions; all IAM mutation commands enforce their own capabilities.
- P1R-B5a CLOSED (authored). Membership revocation idempotent; ADR-021 refined.
- P1R-L9 CLOSED (authored). /config/keys requires authentication.
- P1R-J3d CLOSED. Actions pinned to verified SHAs (GitHub API, 2026-12-10).
- P1R-J1 STILL OPEN — owner action. CI now hard-fails without requirements.lock.
- NEW: platform continuity (ADR-027), one-time installation (0024), inactive-org
  policy (ADR-028), full RFC 5646 grammar, populated legacy-upgrade gate,
  precise IntegrityError translation. All authored; NOT executed by the agent.
- ACCEPTED RISK (owner ratification requested): unsalted identity_digest kept
  for Phase 1 correlation; HMAC + versioned key + rotation plan is a Phase-2
  prerequisite; no historical migration (v0 semantics preserved).
- ADR-016 Accepted (owner P1R-2 directive) with minimum operational requirements;
  external alerting remains a deployment prerequisite.

## P1R-2 race-test isolation (2026-12-11)
- The fix4 note claiming test_platform_continuity_races.py needed no change was
  WRONG: the continuity invariant is GLOBAL, and shared-DB platform grants from
  test_platform_authority_protection let BOTH concurrent revocations succeed
  (observed CI: 2 x revoked). The race test now builds its OWN fresh database,
  matching the integration continuity tests. Production code was correct;
  assertions were STRENGTHENED (exactly one winner, typed denial, denial audit).

## P2.1 parties (authored 2026-12-11, re-audited build; execution pending)
- P21-01 All P2.1 code/tests/migration authored; the authoring agent executed
  nothing (no shell/DB/Git). On-device gates run via apply script; CI pending.
- P21-02 Role-history design: one membership row per (party, role) + audit-trail
  history (not grant-style multi-row). Owner ratification requested.
- P21-03 `other` role excluded; catalogue extension = code + new migration.
- P21-04 Validation limits: phone E.164-shaped, email pragmatic, country
  format-only (registry membership NOT claimed). No new dependencies.
- P21-05 ADR-028 applied with NO mdm exemption (party deactivation also requires
  an active org). Owner awareness requested.
- P21-06 Audit minimization: contact/address metadata = field names + ids only;
  `phone` added to redaction substrings; reads unaudited (P1.4 policy).
- P21-07 Existing deployments: re-run provision_ci_roles.py (mdm grants) and
  org-admin bootstrap (capability attach). Migration 0025 grants nothing.
- P21-08 requirements.lock EXISTS in-tree; ENV-04/P1R-J1/CHANGELOG "absent"
  text is stale. Reconcile (owner).
- P21-09 Substring search is an org-bounded ILIKE scan (no pg_trgm; deferred).
- P21-10 Party updates are last-writer-wins under FOR UPDATE (no If-Match).
- P21-11 RE-AUDIT FIX (F1): primary contact/address switches use demote ->
  session.flush() -> promote/insert under the party lock. SQLAlchemy emits
  INSERTs before UPDATEs within a mapper; staging-only would violate
  uq_party_contact_primary / uq_party_address_primary. Regression:
  test_f1_set_new_primary_demotes_old_without_unique_violation + both
  concurrency primary-race tests. Demoted ids recorded in audit metadata.

- P21-12 FIXED (found by operator local run). test_party_migration_names.py anchored
  "CREATE INDEX" to line start, but migration 0025 keeps index DDL inside Python
  string literals (indented, quoted). The migration side extracted NOTHING and the
  gate reported 13 phantom ORM-only indexes; ORM and migration actually AGREED.
  Extractor now reads _INDEXES and the CREATE TABLE constants via AST, asserts
  non-empty on both sides, compares table/uniqueness/partial predicate, and carries
  a non-vacuity self-check. No production, migration or ORM change was needed.
- P21-13 FIXED (same re-audit). test_party_api mass-assignment assertion compared
  created_by_id against an absent response field's "" default (always true, proved
  nothing). Now asserts persisted created_by_id/updated_by_id equal the authenticated
  actor, id != forged id, and protected fields absent from the response. Also removed
  an unused local and a dead ternary in the P2.1 tests.

## P2.2 products (authored 2026-12-11; execution pending)
- P22-01 DECISION REQUIRING RATIFICATION: the product base/default unit is
  DEFERRED to P2.3. No UoM abstraction exists in the repository; creating one
  here would be a competing model. P2.3 must add the unit reference via a new
  expand-contract migration. No unit token, dimension or conversion factor was
  invented. A unit test asserts migration 0026 contains no UoM artefacts.
- P22-02 DECLARED DEVIATION: category hierarchy mutations use an organization-scoped
  advisory transaction lock (cycle/depth is a hierarchy-wide invariant, not a
  single-row one). Follows the accepted ADR-022 D5 precedent. DB trigger is the
  backstop. Owner awareness requested.
- P22-03 DECISION: product/variant/category CODES are mutable (P0.3 D14 documents
  snapshot master values, so corrections cannot rewrite history), while attribute
  code/value_type/is_variant_defining, variant combination_key and defining values
  are IMMUTABLE. Owner ratification requested.
- P22-04 LIMITATION: attribute definitions are organization-wide. Adding a NEW
  variant-defining attribute does not retroactively rekey existing variants;
  define attributes before creating variants. Per-category applicability deferred
  to P2.5 governance.
- P22-05 LIMITATION: category depth capped at 8 levels (7 ancestors) in rules and
  trigger. Technical bound, not a business policy value.
- P22-06 Enum options are APPEND-ONLY (DB trigger). Removing an option would
  invalidate persisted values; deactivating an attribute preserves existing values
  and refuses new assignments.
- P22-07 All P2.2 code/tests/migration authored; the authoring agent executed
  NOTHING (no shell/DB/Git). On-device gates run via scripts/apply_p22_products.sh;
  CI pending.
- P22-08 INHERITED BLOCKER: the task premise said "P2.1 completed, CI green", but
  STATUS.md records P2.1 CI run ids as PENDING and a local re-run as PENDING.
  P2.2 acceptance inherits that evidence gap. Owner must supply run ids.
- P22-09 Existing deployments: after alembic upgrade head (0026), re-run the
  org-admin bootstrap so org_admin attaches the 7 new mdm:product* capabilities.
  Migration 0026 grants NOTHING to roles. mdm schema grants already exist.

- P22-10 FIXED (operator local run). test_no_unit_of_measurement_is_introduced scanned
  the WHOLE migration file, so the docstring "P2.3 owns UoM" matched the token "uom".
  Documentation was NOT deleted to satisfy the guard. The scan is now restricted to
  AST-extracted DDL (CREATE TABLE constants + _INDEXES) and to ORM column names, with
  non-vacuity self-checks in both directions.
- P22-11 FIXED (same run). Product read routes used a module-level `ReadCtx` Annotated
  alias. FastAPI resolves it, but test_route_authorization inspects each function's own
  annotations and could not see the guard (8 routes flagged). Guards are now INLINED on
  every read route, matching every other module. The gate was NOT weakened. CONVENTION:
  do not hide authorization dependencies behind module-level aliases.
- P22-12 FIXED (re-audit, would have failed PG tests). handle_create_variant flushed
  OUTSIDE the IntegrityError boundary. The variant INSERT carries both the code and the
  combination unique constraints, so duplicates escaped as raw IntegrityError instead of
  mdm.variant_conflict — the P15-18 defect class. Flush + value inserts + audit + commit
  now share ONE boundary. The flush is still required (value rows need the parent row).
- P22-13 FIXED (re-audit). get_product_variant scanned list_variants(limit=200) to find
  one id, so a legitimate variant beyond the first page would 404. Added keyed
  queries.get_variant; the route uses it.
- P22-14 FIXED (re-audit). category_ancestors raised ProductNotFoundError for a missing
  CATEGORY and variant_attributes raised ProductNotFoundError for a missing VARIANT.
  Now CategoryNotFoundError / VariantNotFoundError. Also removed the vacuous
  pytest.raises(Exception, match="") assertion and narrowed normalize_code's error
  parameter to type[AppError], dropping two type: ignore comments.

## P2.3 units of measurement (authored 2026-12-11; execution pending)
- P23-01 DECISION REQUIRING RATIFICATION: conversion factors use NUMERIC(24,12),
  a documented deviation from the P0.3 (18,6) rate ladder. Rationale: factors
  are definitional constants; (18,6) would truncate the exact historical maund
  (37.32417216, 8 dp) and silently change a commercial definition. Result
  envelope matches the (24,12) shape; stored quantities remain (18,3) per P0.3.
- P23-02 DECISION REQUIRING RATIFICATION: MAUND is org-defined, never seeded.
  The historical derivation (576/7 lb x 0.45359237 kg/lb = 37.32417216 kg exact)
  is documented; tests use it as an EXPLICIT policy fixture per P0.4 D8. No
  alternative maund definitions were invented.
- P23-03 Rounding policy: single final quantize, scale 12, ROUND_HALF_EVEN,
  context 28, identity short-circuit exact. Underflow/overflow are explicit
  422 errors, never silent zeros. Property tolerances are DERIVED from the
  0.5e-12 quantization bound amplified by factor ratios (<=1e-6 for the tested
  factor range), not approximate fudge factors.
- P23-04 Universal unit factors immutable forever; redefinition = new code.
  Packaging factors immutable per row; supersede via deactivate+create;
  partial unique active pair; history preserved. Later posted transactions
  MUST snapshot factor+code (P0.3 D14) — recorded as a P2.4+ dependency.
- P23-05 Volume canonical is LITRE (m3 = 1000 L exact); both choices exact,
  litre chosen for commercial naturalness. Owner awareness.
- P23-06 hypothesis not verified in the lockfile; property tests are
  deterministic seeded grids (no new dependency). Revisit if hypothesis is
  formally adopted.
- P23-07 All P2.3 code/tests/migration authored; the authoring agent executed
  NOTHING (no shell/DB/Git). On-device gates via scripts/apply_p23_uom.sh;
  CI pending for head 0027.
- P23-08 Existing deployments: after upgrade, re-run provision_ci_roles.py
  (mdm grants already listed) and the org-admin bootstrap (4 new capabilities);
  then an org admin calls POST /api/v1/mdm/units/provision-standard.
- P23-09 P2.1/P2.2 CI green is OWNER-REPORTED (2026-12-11); run ids were not
  captured in the snapshot. Record them when available.

- P23-10 FIXED (local run). test_maund_is_not_a_system_constant scanned the whole
  catalogue source, so the docstring DOCUMENTING the derivation tripped it
  (P22-10 class repeated). Scan is now AST-assignment-scoped with a non-vacuity
  check; documentation was NOT deleted.
- P23-11 FIXED (local run). Expected 2.5 MAUND->KG was transcribed 93.3104404;
  independent hand computation (x5 = 186.6208608, /2) gives 93.3104304. The
  engine was correct; the test expectation was wrong.
- P23-12 FIXED (local run, PRODUCTION). convert() quantized before the envelope
  check, so huge intermediates raised raw decimal.InvalidOperation (500) instead
  of mdm.conversion_overflow. Magnitude is now checked before quantize, the
  quantize is guarded, and the post-check catches rounding across the boundary.
- P23-13 FIXED (re-audit, PRODUCTION). uom_queries imported ProductNotFoundError
  from uom_errors, which never defined it (ImportError on first use); now imported
  from product_errors. UnitRepository._any_ref compared a Mapper to a Table and
  built a cartesian query, so an in-use unit could look free; replaced with one
  explicit is_referenced.
- P23-14 FIXED (re-audit, PRODUCTION). handle_set_base_unit staged demote+promote
  and flushed once; same-mapper UPDATEs are emitted in PRIMARY-KEY order, so the
  partial unique base index could be violated (F1 class). Now demote -> flush ->
  promote inside the IntegrityError boundary. Seven route sites also resolved
  rows by scanning a 200-row page (P22-13 class); replaced with keyed reads.

- P23-15 RESOLVED (operator local run). ruff S311 flagged random.Random(seed) in
  the P2.3 property grid. S311 is a cryptographic-suitability rule; the grid is a
  fixed-seed reproducibility fixture (P0.4 D10), never key material. Annotated at
  that ONE call site with a rationale. S311 was NOT added to the global test
  per-file-ignores, so real misuse elsewhere still fails the gate. No mathematical
  behaviour changed.

- P23-16 FIXED (operator local run). test_rounding_across_envelope_boundary_overflows
  asserted that 999999999999.999999999999 overflows the 10^12 envelope. It does not:
  that value has EXACTLY 12 decimal places, so quantizing to scale 12 is a no-op.
  The engine was correct; the expectation was wrong (third wrong expectation in
  this one test after P23-11 and the 1e-6/1e-12 factor error). Replaced with a
  positive acceptance assertion, plus two GENUINE crossings reachable with valid
  inputs: (10^6 - 10^-8)(10^6 + 10^-8) = 10^12 - 10^-16 exercises the POST-quantize
  guard, and (10^6 - 10^-12)(10^6 + 10^-12) = 10^12 - 10^-24 rounds to exactly 10^12
  at context 28 and exercises the PRE-quantize guard. Both guards now have real
  coverage. No production code or migration changed.

## P2.4 storage locations (authored 2026-12-11; execution pending)
- P24-01 DECISION REQUIRING RATIFICATION: storage locations live in the `org`
  module/schema, extending P1.3, NOT in `mdm`. `mdm` already depends on `org`;
  putting locations in `mdm` would force `org -> mdm` for warehouse/child checks
  and create a module cycle (P0.2 D6). P0.1 D7 lists location under inventory's
  OPERATIONAL ownership (movement lines); master-data location identity is
  structural and inventory will FK to org.storage_location later.
- P24-02 Hierarchy strategy: adjacency list + two composite self-FKs (org and
  warehouse) + ancestor-walk trigger + organization-scoped advisory lock.
  Rejected ltree/materialized path/closure table (new extensions, reparent cost).
- P24-03 CAPACITY DEFERRED. A capacity unit FK to mdm.unit_of_measure would create
  the org -> mdm cycle. No mass/volume/area/count capacity column exists. Extension
  path: when inventory arrives, either capacity moves to a module that may depend
  on both, or an ADR grants org an approved mdm dependency. floor_level is an
  integer locator, not a measurement.
- P24-04 WAREHOUSE TYPE DEFERRED. org.warehouse columns/commands/DTOs/APIs are
  unchanged. No P2.4 invariant needs a warehouse classification; operational
  meaning lives on location type + purpose. Only uq_warehouse_org_id was added
  as a composite-FK target.
- P24-05 REPARENTING restricted to CHILDLESS, ACTIVE nodes so depth validation
  stays complete without recursive subtree re-height computation. Subtree moves
  are a documented extension.
- P24-06 LIFECYCLE ASYMMETRY: location deactivation is REFUSED with active
  children (mirrors BranchHasActiveWarehousesError); warehouse deactivation
  behaviour is UNCHANGED from accepted P1.3 (permissive, non-cascading). Owner
  may ratify tightening warehouse deactivation later via a corrective change.
- P24-07 LEAF TYPES (bin, floor_location) cannot be parents (DB trigger). This is
  the concrete "contradictory combination" guard. Relaxation = new migration.
- P24-08 location_type is IMMUTABLE; purpose is mutable. A type change could
  retroactively invalidate existing children under the leaf-parent rule.
- P24-09 Subtree retrieval refuses oversized trees (500 nodes) with
  org.location_subtree_too_large rather than silently truncating.
- P24-10 All P2.4 code/tests/migration authored; the authoring agent executed
  NOTHING (no shell/DB/Git). On-device gates via this apply script; CI pending
  for head 0028.
- P24-11 Existing deployments: after upgrade, re-run provision_ci_roles.py (org
  grants already listed) and the org-admin bootstrap so org_admin attaches the
  5 new org:locations.* capabilities. Migration 0028 grants NOTHING to roles.
- P24-12 P2.1/P2.2/P2.3 CI green is OWNER-REPORTED (2026-12-11); run ids were not
  captured in the snapshot. Record them when available.

- P24-13 FIXED (CI run). P2.4 test fixtures built "unique" codes from
  uuid7().hex[:10], which is the TOP 40 BITS OF THE MILLISECOND TIMESTAMP.
  Every code generated inside the same 256ms window was identical, so seeds
  collided on uq_organization_code and uq_warehouse_org_code both within a
  test (org A vs org B, WH01 vs WH02) and across tests (committed rows persist).
  Production constraints were CORRECT; the fixture was wrong. Codes now use
  uuid7().hex[-16:] (the random tail, ~62 bits, 17 chars with prefix, safe for
  String(20+) columns). Gate: tests/unit/org/test_location_fixture_codes.py.
- P24-14 FIXED (re-audit). test_inactive_parent_and_depth_cap built its 8-level
  chain with a BIN at level 7 and then attempted a child under level 6, which
  has only 6 ancestors and is legal, so LocationDepthError was never raised.
  Split into test_inactive_parent_rejects_children and
  test_depth_cap_allows_eight_levels_and_rejects_the_ninth; the chain is now
  NON-LEAF at every level and the 9th level is attempted under the DEEPEST node,
  exercising the depth rule rather than the leaf-parent rule. Reparent overflow
  is asserted too.

- P24-15 FIXED (CI run). test_self_parent_cycle_leaf_and_cross_warehouse_rejected
  expected LocationCycleError when reparenting a node to ITSELF, but
  handle_reparent_location checks has_children BEFORE the self-parent guard, so a
  node WITH children correctly reports LocationHasChildrenError for any target.
  The engine was right; the premise was wrong. Self-parent is now asserted on a
  CHILDLESS node, and test_reparent_guard_order_reports_children_before_self_parent
  PINS the order so it cannot drift silently. No production change.
- P24-16 FIXED (CI run). test_inactive_warehouse_and_inactive_org_policies issued
  UPDATE org.organization SET status='inactive' while the branch was still active.
  Migration 0016's fn_organization_status() correctly raised
  org.organization_has_active_branches. The scenario now walks the documented
  lifecycle order warehouse -> branch -> org, matching the accepted P1 suite
  tests/integration/test_inactive_org_policy.py, and no longer re-activates the
  warehouse mid-test. Also asserts ADR-028 read availability for ancestors.

- P24-17 FIXED (operator local run). The audit-atomicity fixture built
  UPDATE org.{table} ... with an f-string, which ruff S608 correctly flags as a
  SQL-construction hazard even though the table name came from test literals.
  Replaced with THREE module-level literal statements and explicit per-table
  helpers. S608 was NOT suppressed and no per-file ignore was added; ruff itself
  is the permanent gate for this hazard. No production or migration change.

## P2.5 governance and import (authored 2026-12-14; execution pending)
- P25-01 SCOPE DEFERRAL REQUIRING RATIFICATION: warehouse, storage_location,
  product_variant, party_contact, party_address and party_role are NOT importable
  or exportable in P2.5. Warehouse/location import would require widening the org
  facade to expose COMMAND handlers (its accepted shape is read-only) and carries
  branch semantics deferred by ADR-025; the org warehouse handler signature could
  not be verified from the snapshot. Variants need structured multi-attribute
  payloads. Extension path: export the needed org commands through the org facade
  with an ADR, then add adapters; no importer change is required.
- P25-02 TRANSACTION SEMANTICS: create-only, PER-ROW transactions, preview-gated,
  explicit partial success. All-or-nothing would require rewriting accepted
  command handlers, which is forbidden. Already-committed rows are never rolled
  back. Owner ratification requested.
- P25-03 DECLARED DEVIATION from ADR-009: execution uses a SESSION-scoped
  pg_try_advisory_lock because delegated handlers commit per row and would release
  a transaction-scoped lock. Released in finally. Follows the P15-03 precedent.
- P25-04 NO MULTIPART: raw text/csv body avoids an unverified python-multipart
  dependency. The 1 MiB cap is enforced in code before parsing, but the HTTP body
  is read into memory first. A hard reverse-proxy body limit (Caddy) is REQUIRED
  defence in depth and must be configured at deployment.
- P25-05 Updates/overwrites and automatic merging are NOT implemented. Conflicts
  are reported, never resolved silently.
- P25-06 XLSX is NOT supported: no verified spreadsheet dependency in the lockfile.
- P25-07 No async workers, queues, Celery or Redis. Synchronous execution within
  the documented limits. Cancellation is NOT supported and no CANCELLED state
  exists; a job interrupted mid-execution stays 'processing' and is resumable.
- P25-08 import_row.entity_id is deliberately NOT a foreign key: it references one
  of seven tables. Integrity comes from the creating handler.
- P25-09 Governance findings are advisory, bounded to 200 per check, and never
  merge, delete or mutate. Duplicate name detection is a WARNING, not an identity
  assertion.
- P25-10 All P2.5 code/tests/migration authored; the authoring agent executed
  NOTHING (no shell/DB/Git). CI pending for head 0029.
- P25-11 Existing deployments: after upgrade, re-run provision_ci_roles.py and the
  org-admin bootstrap so org_admin attaches the 6 new capabilities. Migration 0029
  grants NOTHING to roles.
- P25-12 P2.1-P2.4 CI green is OWNER-REPORTED; run ids were not captured in the
  snapshot. Record them when available.

- P25-13 FIXED. ImportFileTooLargeError used HTTP 413, which is not in the
  approved status set enforced by test_error_taxonomy. Changed to 422. The gate
  was NOT widened at that time; oversize files are still rejected. Later the
  request-body-limit remediation added 413 to the approved set for
  platform.request_body_too_large; ImportFileTooLargeError remains 422.
- P25-14 FIXED. test_malformed_files_rejected expected b"code\nA\n" to fail. A
  one-column header plus one data row is WELL-FORMED CSV; the parser was right.
  Replaced with a header-only file and added a positive pin for the valid case.
- P25-15 FIXED. governance_repositories used func.count without importing func.
- P25-16 FIXED (CRITICAL). The import row payload was a JSONB OBJECT re-read as
  zip(keys, values). PostgreSQL JSONB does NOT preserve object key order (length
  then bytes), so fields would silently misalign for any template whose order
  differs (e.g. product). Payload is now {"headers": [...], "cells": [...]}.
  Regression: test_multi_column_payload_field_alignment (requires PostgreSQL).
- P25-17 FIXED. Preview/execution re-validated NORMALIZED values, turning
  options=["raw","sella"] into "['raw', 'sella']" and raising false blocking
  errors. Persisted cells are now the RAW trimmed strings, so preview and
  execution run the identical validate_row path.
- P25-18 FIXED. import_adapters used __import__() to reach infrastructure, which
  the AST module-boundary gate cannot inspect. Normal imports now; a security
  test's vacuous `assert ... or True` was replaced with real assertions.
- P25-19 FIXED. The structural check ran with PYTHONPATH=backend/src/pyrb, so
  pyrb/platform shadowed the stdlib platform module. Correct path: backend/src.
- P25-20 FIXED. Export parent-code subqueries correlated the SAME entity
  (id == parent_id) and were always NULL; now aliased. Duplicate scans filtered
  an arbitrary page in Python; now GROUP BY / HAVING count > 1.
- P25-21 DECISION: export returns a TYPED response carrying csv_text rather than
  a bare Response, keeping the 2xx contract typed. Stored values are never
  altered by formula neutralization.
- P25-22 FIXED (REPEAT of P22-10/P23-10). The verification scan grepped for
  "__import__(" and matched the DOCSTRING documenting the removed hazard, so the
  script aborted before any gate ran. The scan is now AST-based: only Call nodes
  are inspected, prose is invisible by construction, and a synthetic sample
  proves the detector is not vacuous. Documentation was NOT deleted.
- P25-23 FIXED. Rewritten governance_repositories had a 102-character line.
- P25-24/25 FIXED. Fragile string anchors silently no-opped: an import was
  inserted twice (F811) and a commands import replacement did not match after
  ruff had re-sorted it, leaving `categories` undefined (F821). All affected
  test files were rewritten WHOLESALE. Anchor patching is abandoned for these
  files.
- P25-26 PRE-EMPTED (mypy, not yet observed). export_rows assigns different
  tuple shapes per branch, so stmt is annotated Select[Any]; export_master_data
  narrows the JSONB value with isinstance before iterating it.

- P25-27 FIXED (mypy, PRODUCTION). import_adapters.create_record reused the
  throwaway name `_warnings` for TWO different return types:
  handle_create_party returns list[DuplicateWarning] while handle_create_product
  returns list[ProductDuplicateWarning]. mypy infers the type from the first
  binding and rejected the second. Now `_party_warnings` / `_product_warnings`.
- P25-28 FIXED (mypy, PRODUCTION). handle_execute_import bound `job` from
  _locked_job() -> ImportJob (non-optional), then the broad `except Exception`
  handler reassigned it from get_for_update() -> ImportJob | None. That violates
  the inferred type and shadows a variable whose non-null guarantee the function
  relies on. The handler now uses a separate name `current`.
- P25-29 PROCESS FIX. Earlier scripts aborted at the first failing gate, so a
  prose-matching scan (P25-22) and cosmetic lint errors starved mypy and pytest
  of any run. Fix scripts now run the FULL gate chain, collect every failure,
  print a summary, and exit non-zero at the end.
- P25-30 FIX-SCRIPT DEFECT. The first P25-28 patcher asserted exactly ONE except
  handler in handle_execute_import; there are THREE (AppError and
  UnresolvedReferenceError per row, plus the broad Exception handler). It aborted
  before patching. The patcher now selects the handler by EXCEPTION TYPE and
  proves the two per-row handlers remain byte-identical. No production behaviour
  changed by this correction.

- P25-31 FIXED (CI run, PRODUCTION GAP). Executing an import delegates to the
  existing handler, which re-checks the TARGET ENTITY's create capability (AC-02).
  Preview did NOT check it, so a unit import previewed as preview_ready and then
  failed every row with iam.forbidden, ending completed_with_errors. That is the
  weak-preview path the specification forbids. adapters.REQUIRED_CAPABILITY maps
  each entity type to its capability and adapters.require_entity_capability is now
  called by BOTH preview and execution. Authorization was NOT weakened: an import
  remains unable to escalate privilege. Regression:
  test_import_cannot_escalate_entity_privileges.
- P25-32 FIXED (CI run, TEST DEFECT x8). test_import_lifecycle.py and
  test_import_security.py built ALL from import + product permissions only,
  omitting uom_permissions. The security seeds create a unit through the normal
  handler, so all six failed at seed with AuthorizationDeniedError; the lifecycle
  jobs failed every delegated row (failure 1) and therefore found nothing to
  report as already_exists (failure 2). Both contexts now include uom_permissions.
- P25-33 DOCUMENTED: the dual-capability requirement is now stated in the mdm
  charter and the getting-started guide, so operators grant it deliberately rather
  than discovering it through failed rows.

- P25-34 FIXED (CI run, TEST DEFECT; repeat of the P22-15 / P24 class).
  test_cross_tenant_row_insert_rejected_by_composite_fk inserted row_number=1,
  which the seeded import job already owns. A unique index is enforced during
  the heap insert while foreign-key RI triggers run AFTER INSERT ROW, so
  uq_import_row_job_number fired first and the composite FK was never reached.
  The assertion therefore proved the wrong mechanism. The INSERT now uses an
  UNUSED row number (999) so every other invariant holds and the foreign
  (organization_id, job_id) pair is the only violation. Production constraints
  were CORRECT; no constraint was weakened and no migration changed.
  LESSON: an FK proof must isolate the FK from every other constraint that can
  fire earlier (unique indexes, CHECKs, BEFORE triggers). This is the third
  occurrence of the class; review any remaining INSERT-based FK proofs.

## Phase 2 remediation (authored; execution evidence pending)
- P2R-01 FIXED (F1, CRITICAL). The import mutex used a SESSION-level advisory lock
  acquired through the work Session. Delegated handlers commit, returning the
  Connection to the pool; the lock stayed on the physical connection, unlock ran
  elsewhere and returned False, and a Session reusing that pooled connection could
  RE-ACQUIRE the same key (advisory locks are re-entrant per physical session) and
  bypass the mutex. Replaced with a DEDICATED pinned AUTOCOMMIT connection held for
  the whole execution; unlock is checked and a failed unlock INVALIDATES the
  connection so it is discarded, not pooled. Key is a stable SHA-256 derivation into
  the signed 64-bit space; 128->64 bits cannot be injective, so collisions remain
  possible and produce a spurious ImportBusy (fail-closed), never a bypass.
  Regression: tests/integration/mdm/test_import_lock_ownership.py asserts backend
  PIDs across commits and forced pool turnover.
- P2R-02 FIXED (F2). validate_row is now the SINGLE path for preview and execution
  and calls the existing pure domain validators (uom_rules, product_rules, party
  rules), translating AppError into RowIssue. Codes are normalized and format
  checked; factors use validate_factor (positive, scale, envelope); reserved UoM
  codes, attribute range order and party registration/type are enforced at preview.
- P2R-03 FIXED (F3). Reference resolution uses NEW active_* lookups. Identity
  probes stay status-agnostic on purpose: collapsing them would make preview say
  'new' while execution said 'already exists'.
- P2R-04 FIXED (F4). mdm.import.approved is recorded in the SAME transaction as the
  approval transition; audit failure rolls the approval back. No CSV content logged.
- P2R-05 FIXED (F7). Duplicate natural keys inside one file are detected at preview
  using entity-specific normalized tokens; the later row is blocked and names the
  first row. Only non-blocked declarations feed same-file reference resolution, so
  references stay unambiguous.
- P2R-06 FIXED (F8). Export detection uses NFKC plus full whitespace stripping, so
  LF and full-width prefixes are covered. Tests assert the GENERATED CSV, not only
  the helper. Limitation: quoting plus a leading quote is a mitigation, not a
  universal guarantee across every spreadsheet application.
- P2R-07 PARTIAL (F6). ASGI middleware bounds buffering at 1 MiB and rejects before
  the route runs, covering absent/incorrect Content-Length and chunked bodies.
  deploy/Caddyfile.example added. PRODUCTION PROTECTION IS INCOMPLETE until the
  ingress limit is actually deployed and verified. Do not report it as verified.
- P2R-08 DEFERRED (F5). Payload retention window is a BUSINESS/OWNER decision
  (data minimisation vs retry window). No value invented. Owner must ratify the
  window and the terminal-state clearing policy before implementation.
- P2R-09 DEFERRED (F9). ImportRow state-transition enforcement needs migration 0030
  AND inspection/reconciliation of existing rows. No database access was available,
  so writing the guard would violate the requirement to reconcile data first.
- P2R-10 DEFERRED (F10). Storage-location effective usability changes the accepted
  org public API contract (LocationResponse). Option A (block warehouse
  deactivation) vs Option B (derived effective status) requires owner ratification.

- P2R-11 FIXED (operator run). ruff RUF001/RUF002 flagged INTENTIONAL full-width
  formula prefixes written as literal glyphs in a docstring and test strings.
  The docstring now names the code points (U+FF1D etc.); the tests construct the
  same runtime characters with chr(0xFF1D)... so the SOURCE is ASCII while the
  tested behaviour is unchanged. No gate weakened, no coverage removed.
- P2R-12 FIXED (operator run, FALSE-GREEN HARNESS). Termux has no /tmp, so
  `python -m mypy > /tmp/...` never ran and the else-branch grepped a missing file
  and printed 'only the argon2 cascade'. Gate logs now live in repo-local
  .gate-logs/, and a missing/empty mypy log is a FAILED gate, never an argon2 pass.
  mypy had NOT actually been verified before this fix.

- P2R-13 FIXED (mypy, PRODUCTION). import_rules passed lambdas with DEFAULTED
  parameters into a slot typed Callable[[], Any]; mypy cannot infer lambda
  parameter types against a zero-parameter expected signature ("Cannot infer type
  of lambda", 5 sites). All such lambdas are now functools.partial, which is
  properly typed and genuinely zero-arg. Also replaced error=AppError with the
  concrete ProductInvalidError, removing a latent abstract-base instantiation risk.
- P2R-14 FIXED (mypy, PRODUCTION). governance_repositories.export_rows assigned
  heterogeneous multi-column selects to one `stmt: Select[Any]`. The SQLAlchemy
  mypy plugin types Select over the SELECTED COLUMN TYPES, so a 6-column select is
  Select[str, str, str | None, ...] and is NOT assignable to Select[Any]. Each
  branch now owns its own statement variable and executes in-branch. Fully typed;
  no Any escape hatch and no type: ignore.

- P2R-15 PARTIAL FIX (F5). Raw payload minimisation is now implemented for every
  row state that can NEVER need its input again: created (already), already_exists
  and blocked. blocked rows are terminal because 'validation_failed' has NO
  outgoing transition in fn_import_job_guard. Validation metadata (error_code,
  error_field, error_detail, natural_key) is always retained, and ImportRowView
  never exposed payload, so nothing user-visible is lost.
  Time-based purging of RETRYABLE rows (pending/failed) is implemented as
  POST /api/v1/mdm/imports/purge-payloads with older_than_days REQUIRED and NO
  DEFAULT: the retention period is a business decision (P0.1 rule 26) and is not
  invented in code. Only terminal jobs are eligible, so active retry state is
  never destroyed. A purged retryable row is marked mdm.import_payload_expired and
  excluded from executable_rows, so retry skips it instead of failing on a
  malformed payload. Idempotent; organization-scoped; audited as
  mdm.import.payloads_purged (count only, never content).
  STILL OPEN: the owner must set the operational retention window and schedule the
  call. Abandoned 'uploaded'/'preview_ready' jobs are deliberately NOT purged; an
  abandonment policy is a separate owner decision.
- P2R-16 TOOLING (F9 prerequisite). scripts/import_row_state_census.py added:
  READ-ONLY census of job/row status distribution, payload presence, and
  inconsistency candidates. Migration 0030 is still NOT written; it requires this
  census output plus owner authorisation, per the remediation's data-reconciliation
  requirement.

- P2R-17 FIXED (F10, Option B chosen under the audit's delegated authority).
  LocationView/LocationResponse gain an ADDITIVE derived `effective_status`.
  `status` remains the location's own stored value and is NEVER mutated to
  produce it; P1.3 warehouse deactivation semantics are unchanged (Option A was
  NOT chosen). effective_status = location active AND warehouse active AND every
  ancestor active. The ancestor walk uses a bounded upward closure (at most
  MAX_ANCESTORS queries per request, not per row) and FAILS CLOSED on an
  unresolvable ancestor, so direct-SQL parent tampering cannot make a location
  look usable. All five command-result routes now RE-READ via get_location so
  they cannot report 'active' under an inactive warehouse.
- P2R-18 HARNESS FIXED (third occurrence). The F5 script's structural check
  imported an api package, pulling iam.api -> auth_service -> argon2 (absent
  locally), and it widened the lint scope to scripts/, surfacing pre-existing
  operator-script findings that CI does not enforce. scripts/local_gates.sh now
  mirrors CI's EXACT perimeter (ruff/mypy/bandit/lint-imports on src tests from
  backend/), uses repo-local logs, treats a missing mypy log as FAILURE, and never
  imports an api package in structural checks. The scripts/ findings (S603 argv
  subprocess without shell, S314 parsing our own pytest JUnit output, two long
  GRANT strings) are outside CI scope and accepted with rationale; no noqa added.

- P2R-19 FIXED (F9). Migration 0030 replaces mdm.fn_import_row_guard with identity
  immutability PLUS the legal transition graph derived from actual application
  paths: pending -> blocked|already_exists|created|failed; failed ->
  created|already_exists; created/already_exists/blocked are terminal. A status
  that does not change is always permitted, so payload retention and updated_at
  maintenance still work.
  DEFERRAL RE-ANALYSIS: F9 was previously deferred pending a row-state census on
  the grounds that existing data might violate the new constraint. That is true
  for a STATE constraint but NOT for a BEFORE UPDATE TRANSITION trigger, which
  constrains future transitions only. No existing static row can violate it, so
  no reconciliation is required. Deliberately NOT added: any constraint that
  inspects existing state (e.g. "terminal rows must have NULL payload"), which
  would require reconciliation first. scripts/import_row_state_census.py remains
  useful operational awareness, not a blocker.
  CREATE OR REPLACE FUNCTION keeps the existing trigger binding: no table rewrite
  and no long ACCESS EXCLUSIVE lock. No permission seed, so the frozen-seed list
  in test_migration_history is deliberately NOT extended.
- P2R-20 PROCESS. A repo-wide `ruff --fix --unsafe-fixes` modified
  scripts/assert_least_privilege.py, a CI security-verification script unrelated to
  F5/F10. The apply script now detects and displays that diff and reverts it only
  under an explicit REVERT_UNRELATED=1. It is outside CI lint scope (src tests).

- P2R-23 FIXED (operator run, FOURTH occurrence of the prose-scanning class).
  The 0030 shape scan walked every string constant, so the module DOCSTRING
  sentence "CREATE OR REPLACE FUNCTION keeps the existing trigger binding" was
  counted as a third function body. Same class as P22-10, P23-10 and P25-22.
  The docstring was NOT reworded: documentation is never deleted to satisfy a
  guard. Instead the extractor now selects bodies by ASSIGNMENT TARGET NAME,
  which excludes docstrings structurally (a docstring is an Expr, not an Assign).
  Made PERMANENT and reusable as scripts/assert_migration_shape.py, with a
  self-test proving it ignores prose and REJECTS a missing body (non-vacuous).
  Future migrations use this checker rather than another one-off heredoc.

- P2R-24 GAP CLOSED (self-audit). F3, F4 and F7 had been implemented WITHOUT the
  regression suites the audit mandated, which violates the rule that a finding is
  resolved only when a test reproduces and prevents the original failure. Added:
  tests/integration/mdm/test_import_approval_audit.py (F4: one event, approver
  identity distinct from uploader, no raw CSV in metadata, audit-failure rollback,
  unauthorized refusal, no duplicate event on re-approval, blocked job cannot be
  approved);
  test_import_reference_and_parity.py (F3: active accepted, inactive
  category/product/unit rejected, missing and cross-org rejected, same-file
  parents-first accepted, and the deliberate identity-vs-reference asymmetry: an
  INACTIVE code still classifies as already_exists because the unique constraint
  covers the code regardless of status; plus F2 preview/approval/execution
  agreement over five invalid-domain inputs);
  test_import_duplicate_keys.py (F7: normalization duplicates, multiple duplicates,
  DB-existing vs in-file duplicate distinguished, same code across entity types,
  composite product_unit key, attribute case duplicate, blocked-first-declaration
  does not poison a later valid row, legitimate same-file reference executes).
  Tests only; no production or migration change.

- P2R-25 FIXED (F5 completion). Abandoned 'uploaded' and 'preview_ready' jobs are
  now purgeable; previously they retained raw CSV indefinitely. An expired PENDING
  row transitions to 'failed' with mdm.import_payload_expired -- pending -> failed
  is a LEGAL transition in migration 0030, so the row reaches a clean state instead
  of lingering as pending with no payload. 'approved' and 'processing' remain
  EXCLUDED because they are committed to execute; an existing regression encodes
  that and was not weakened. Terminal row STATUS is never changed by purge, since
  0030 forbids transitions out of terminal states.
  Added scripts/purge_import_payloads.py (stdlib, real authenticated endpoint, so
  authorization/tenancy/audit are the production path) and
  scripts/verify_ingress_limit.py (proves the deployed body limit).
  The retention WINDOW remains an owner decision: no default exists in code.
  docs/project/PHASE2-DECISIONS.md records a PROVISIONAL 30-day recommendation.
- P2R-26 DOCUMENTATION. docs/project/PHASE2-DECISIONS.md consolidates every
  deferred decision with a recommended disposition and a ratification column.
  docs/project/PHASE2-CLOSURE.md records the finding-by-finding verdict: NOT READY
  pending CI on head 0030 plus the retention schedule and ingress deployment.

- P2R-27 FIXED (CI run, PRODUCTION DEFECT, P0.3 D11 / P11C-06 class). Payload
  clearing silently did nothing, by TWO mechanisms:
  (a) autoflush=False -- preview sets row.status in the session, then
      clear_terminal_payloads issued a SELECT that still saw the OLD 'pending'
      status in the database, matched ZERO rows and cleared nothing;
  (b) expire_on_commit=False -- purge's plain SELECT returned the identity-map
      instance WITHOUT refreshing it. That instance already held payload=None from
      an earlier inline clear, so assigning None again was a NO-OP for the unit of
      work: the function counted rows and returned 1 while emitting no UPDATE.
  Fixes: session.flush() before both helper SELECTs, populate_existing=True on
  both, AND inline payload clearing at every mutation site (preview blocked,
  preview already_exists, execute conflict already_exists) so the common path never
  depends on a re-read. The three failing retention/expiry tests were CORRECT and
  are the regression proof; no assertion was relaxed.
- P2R-28 FIXED (CI run, TEST SQL). test_legal_transitions_still_permitted reused
  :to both as the varchar status value and inside CASE comparisons against text
  literals, so PostgreSQL raised AmbiguousParameter ("text versus character
  varying"). The CASE was removed; destination values are computed in Python and
  bound one parameter per column. This was the risk flagged when the suite was
  authored.

- P2R-29 TOOLING. scripts/verify_ci_evidence.py proves a CI run belongs to the
  expected commit AND that the required suites executed, by parsing the run's
  JUnit artifacts rather than trusting a green job. With pytest -q, passing test
  names are not printed, so a log glance cannot prove per-suite execution. Exit
  codes distinguish FULL (0), PARTIAL (2, no artifacts) and FAIL (1); evidence is
  recorded only on FULL or PARTIAL, never on FAIL. This closes the recurring
  "green CI on an unknown commit" gap.

## P2RES residual findings (authored; execution pending)
- P2RES-01 §3 FIXED. 'uploaded' and 'preview_ready' removed from purge
  eligibility. Purging them destroyed data that preview/approve/execute still
  required, leaving jobs permanently unusable while advertising functionality.
  Abandoned pre-approval retention is now an explicit OWNER decision, not a
  silent clear; no new status was invented.
- P2RES-02 §4 FIXED. mdm:imports.retention.manage seeded by 0031; route AND
  handler require it. IMPORTS_EXECUTE no longer confers deletion authority.
  Migration grants nothing to roles.
- P2RES-03 §5 FIXED. Purge locks each parent job FOR UPDATE in the SAME order as
  the lifecycle handlers and re-checks eligibility under the lock. Approve and
  execute additionally REFUSE any job with expired rows, which is what makes
  "never executable after payload removal" true without a new status.
- P2RES-04 §6 FIXED. CLI now uses CookieJar + HTTPCookieProcessor, capturing the
  real Set-Cookie instead of a nonexistent body field, and refuses redirects so
  the CSRF header cannot be forwarded to another origin.
- P2RES-05 §7C ADDED. Purge reports jobs examined/skipped/affected and rows
  purged, in the response and the audit metadata. No payload content is logged.
- P2RES-06 §8 FIXED. Preview now rejects identical conversion units, category
  self-parent, and (via a shared application-level check) product-unit dimension
  mismatch. Execution still revalidates independently.
- P2RES-07 §9 PARTIAL. 0031 makes entity_id immutable once set. A polymorphic FK
  is deliberately NOT simulated; docs/project/PHASE2-INVARIANTS.md records what
  is DB-enforced versus application-enforced and why.
- P2RES-08 §10 DOCUMENTED + TESTED. Two connections per active import is a
  requirement, not a defect. pool_size=1 is unsupported and fails with a
  controlled pool timeout.
- P2RES-09 §11 FIXED. Stale "SESSION-scoped" lock comments corrected; closure and
  decision documents updated.

- P2CLOSE-01 (F02). The earlier CLI test used a local server that set its OWN
  cookie name, so it proved the cookie jar but not the real login contract. Added
  a uvicorn-hosted real-app test covering Set-Cookie capture, CSRF, missing-cookie
  rejection and invalid credentials.
- P2CLOSE-02 (F03). Added scenarios B (approval first), C (purge/execution
  contention) and E (job becomes ineligible WHILE purge waits on the lock).
  Waiting uses an observable pg_stat_activity lock-wait condition, never a sleep.
- P2CLOSE-03 (F04) OPEN. Retention capability, route and handler are verified, but
  every existing test constructs AuthorizationContext directly. The end-to-end
  org-admin BOOTSTRAP grant is unproven from repository evidence and is reported
  unresolved rather than assumed.
- P2CLOSE-04 (F08/F09). PHASE2-CLOSURE.md rewritten as the single authoritative
  statement; contradictory appended verdicts removed. CLI emits structured
  counters and meaningful exit codes; daily off-peak cron documented.

- P2C-01 (F03) FIXED. test_scenario_c_purge_and_execution_contend actually called
  handle_approve_import. Renamed to ..._approval_contend and a genuine
  purge-versus-EXECUTION race added. The reachable overlap is that 'failed' and
  'completed_with_errors' are in BOTH purge-eligible and executable sets. Both
  orderings are tested sequentially plus one barrier race; see
  docs/project/F03-SCENARIO-EVIDENCE.md. No implementation change was required.
- P2C-02 (D11) FIXED. verify_ingress_limit.py returned exit 0 for an
  application-only 422 and accepted a loopback 413 as PASS. Both could be read as
  ingress verification. Exit 0 means 413 from a non-loopback https origin
  WITHOUT the application problem code; application-only rejections (now 413
  with platform.request_body_too_large) and loopback results exit 2 (NOT_PROVEN).
  D11 remains OPEN until a real deployed probe exits 0; the Render endpoint
  probe later passed on 2026-12-30 (`http_status=413 host=pyrb-web.onrender.com
  loopback=False`, `INGRESS_VERIFIED`).
- P2C-03 (D10) FIXED. The circular gate is removed: D12 is the Phase 3 ENTRY gate;
  D10 is a FEATURE gate within Phase 3. Policy values unchanged.
- P2C-04 (F04) OPEN. The retention capability is registered and enforced, but the
  end-to-end org-admin BOOTSTRAP grant is still undemonstrated. The bootstrap
  entry point is not visible to the authoring agent; scripts/discover_org_bootstrap.py
  prints the real candidates so an exact test can be written. No test was
  fabricated against a guessed API.

- P2C-05 (F04) IMPLEMENTED, EXECUTION PENDING. Discovery identified the real path:
  bootstrap_installation -> _org_admin_in_session -> org_admin role + membership +
  grant, resolved by resolve_permissions. Added
  tests/integration/iam/test_retention_bootstrap_provisioning.py on a fresh
  database. It proves (a) migration 0031 registers the capability but grants it to
  NO role, (b) the real bootstrap provisions it, (c) the positive purge uses
  RESOLVED permissions rather than a hand-picked set, (d) an ordinary member
  without a grant is denied, (e) a foreign organization is denied.
  F04 is NOT marked fixed until this suite executes in CI.
- P2C-06 EVIDENCE. Run 50467842698 (commit 80eb1792) FAILED verification because
  test_retention_execution_race did not exist yet. That is correct verifier
  behaviour, not a defect. Commit eec0dd8 added it; its CI run has NOT been
  verified. No claim of verification is made for eec0dd8 until
  scripts/verify_ci_evidence.py reports FULL against that exact SHA.

- P2C-07 (F03) VERIFIED. Run 50472192336 on commit
  eec0dd8394d7dffb4dd400fc3f48c1b976bfe1be: 907 JUnit testcases, marker-union gate
  observed, and test_retention_execution_race PRESENT. The genuine
  purge-versus-EXECUTION race has now executed in CI. F03 moves from
  "authored, unexecuted" to FIXED AND VERIFIED.
  The same run correctly reported test_retention_bootstrap_provisioning MISSING:
  that suite was written after eec0dd8 was pushed and is not in that commit.
  That is the verifier working as designed, not a defect.

## Authentication residual design risks (Finding 6 hardening, 2026-12-19)

- P11C-10 RESOLVED — per-source throttling implemented (migration 0034). Lockout
  state moved from global `iam.user.failed_login_count`/`locked_until` (now inert)
  to `iam.login_throttle(user_id, source_hash)`, keyed by account + SHA-256 digest
  of normalized client IP. One source can lock only itself; legitimate users on
  other sources are unaffected. Legacy lock state cleared on upgrade. New table
  granted to `pyrb_app` (SELECT, INSERT, UPDATE, DELETE) and excluded from
  `pyrb_report` reads. Covered by `tests/integration/iam/test_lockout.py`,
  `test_lockout_rollback.py`, `test_password_rehash.py`,
  `concurrency/test_scenario_r3_failed_login.py`, `unit/iam/test_orm_metadata.py`,
  `integration/test_schema_parity.py`, `unit/iam/test_provision_ci_roles.py`.
- P11C-11 DECIDED — single-worker deployment + trusted-proxy configuration
  (not shared limiter storage). `TokenBucket` remains in-process per ADR-010.
  Contract: exactly one uvicorn worker per deployment/host (no `--workers`
  greater than 1 and no multiple app replicas); app bound to loopback behind
  Caddy as sole ingress; `--proxy-headers --forwarded-allow-ips 127.0.0.1`
  (or the actual proxy address) so client IP comes from the trusted proxy, not
  spoofed headers; never expose port 8000 directly; Caddy must overwrite or
  ignore client-supplied forwarding headers from untrusted upstreams. Documented
  in `docs/guides/getting-started.md` ("Production deployment contract
  (P11C-11)") and `deploy/Caddyfile.example`. Failed-login lockout state is
  DB-backed (`iam.login_throttle`, migration 0034), so only the login request
  token bucket is per-worker. Shared storage was not chosen because the
  deployment target is a single host, ADR-010 accepts an in-process limiter
  initially, and adding Redis or another shared store would add infrastructure
  and dependencies outside this workstream. Scaling to multiple workers or
  replicas requires shared limiter storage and an Accepted ADR. Live deployment
  verification remains D11 / Workstream 4.
- P11C-12 DECIDED — keep accepted product behavior; no runtime/schema change.
  Read-only GET/HEAD/OPTIONS requests validate the session and persist
  expiry-driven revocation when already expired (P11C-07), but a successful
  read-only request does not persist a sliding idle-expiry extension. Only
  successful state-changing requests whose command handler commits slide
  `last_seen_at`/`idle_expires_at` (P11C-09). Accepted for P1.1c as explicit
  product/security behavior: idle expiry tracks active write work rather than
  an open read tab, and avoids a session write on every read. Changing this to
  extend on read activity is a product change requiring explicit review of the
  commit path and read load. Regression tests in
  `tests/integration/iam/test_session_read_maintenance.py` pin both the
  no-extension GET path and the committed state-changing slide.

## Config setting_value reporting review (Workstream 3, 2026-12-21)

- DECIDED — keep `pyrb_report` SELECT on `config.setting_value` for now. The
  registered catalogue contains five keys, all non-sensitive scalar strings
  validated by the registry (timezone, currency enum, date-format pattern,
  unit enum, locale). The application write path rejects unknown keys and
  non-string JSON values (object/array/number/bool/null); deployment secrets
  stay in environment/config settings, never in `config.setting_value`.
- Limitation: `config.setting_value.value` is JSONB and can physically hold
  arbitrary JSON via a direct database write or a future definition.
  `SettingDefinition.sensitive` redacts API responses and audit metadata only;
  it is not a database grant and does not protect `pyrb_report` from reading
  the raw row. Reporting table-level SELECT is therefore safe only while no
  sensitive key is registered. Any future sensitive key must remove the
  `config.setting_value` report grant or replace it with a safe view/projection
  in the same change.
- Guarded by `tests/unit/iam/test_provision_ci_roles.py`
  (`test_reporting_config_grant_is_blocked_if_a_sensitive_key_exists`), plus
  registry coverage in `tests/unit/config/test_registry.py` (all current keys
  non-sensitive scalar strings; every validator rejects non-scalar JSON) and
  an allowed-projection check in
  `tests/integration/iam/test_provisioned_role_privileges.py`.

## D10 abandoned-import expiration (Workstream 2, 2026-12-21)

- IMPLEMENTED — migration `0035_mdm_import_expiration.py` adds the explicit
  terminal `expired` import-job status and legal transitions only from
  `uploaded`/`preview_ready` to `expired`; approved, processing, and terminal
  jobs can never transition to expired. No permission seed; registry remains 80.
- The existing daily retention operation (`POST /api/v1/mdm/imports/purge-payloads`
  / `scripts/purge_import_payloads.py`) keeps the D1 explicit-window purge for
  retryable rows in terminal jobs and additionally applies the owner-approved
  fixed 90-day D10 window to `uploaded`/`preview_ready` jobs. Eligibility uses
  the parent job's `updated_at` (last job activity), not row age.
- Expiration locks the parent job `FOR UPDATE` in the canonical order
  (`org.organization` -> `mdm.import_job` -> `mdm.import_row`) and re-checks
  status and `updated_at` under that lock. A concurrent preview/approval that
  wins the lock changes the job status/activity so expiration skips it; an
  expiration that wins first transitions to terminal `expired`, so approval and
  execution fail with `mdm.import_state_invalid`.
- Each expired job records one `mdm.import.expired` audit event in the same
  transaction as the transition and payload clearing (no payload content in
  metadata). Only payload bytes are cleared: the job, its rows, and existing
  audit history are preserved; pending rows become `failed` with
  `mdm.import_payload_expired`. `approved`/`processing` jobs are never expired
  or purged.
- Observability: the API response and CLI structured output include
  `abandonment_window_days`, `abandoned_jobs_examined`, `abandoned_jobs_skipped`,
  `abandoned_jobs_expired`, and `abandoned_rows_cleared` alongside D1 counters.
  A zero-mutation run commits no audit event. The existing daily off-peak cron
  (`docs/guides/getting-started.md`) runs both windows in one call.
- Tests: `tests/integration/mdm/test_import_payload_expiry.py`,
  `test_retention_lifecycle.py` (eligibility boundary, terminal refusal, payload
  removal, preserved history, audit rollback/idempotency, org scope),
  `tests/concurrency/test_retention_concurrency.py` (lock-wait skip and barrier
  approval race), `tests/integration/test_import_expiration_migration.py`
  (fresh and populated 0034->head), and
  `tests/unit/mdm/test_import_expiration_policy.py` (fixed 90-day policy and
  statuses).
- Residual risk: no live deployment scheduler is installed in this repository
  snapshot (D11 now provides a minimal worker entry but no job queue/scheduler;
  scheduled retention remains the documented operator cron), and DB/migration
  coverage is CI-authoritative locally.

## D11 deployment artifacts (Workstream 4, 2026-12-21)

- ARTIFACTS COMPLETE — D11 live ingress verification **VERIFIED (2026-12-30)**
  against the deployed Render frontend (`https://pyrb-web.onrender.com`):
  `verify_ingress_limit.py` exited 0 with `http_status=413
  host=pyrb-web.onrender.com loopback=False` and `INGRESS_VERIFIED`; record the
  `/operations` heartbeat as an operator action. Added `Dockerfile` (non-root,
  pinned `backend/requirements.lock`,
  libpq5 runtime), `.dockerignore`, `docker-compose.yml` (postgres 17, one-shot
  migrate + least-privilege role provisioning, app, minimal worker, Caddy),
  `.env.example`, `deploy/Caddyfile`, and `backend/src/pyrb/worker.py`.
- Topology documented in `docs/guides/deployment.md`: single-host Compose stack
  (`caddy` + `app` + `worker` + `postgres`) matching ADR-013 direction; host
  profile remains Proposed. Caddy is the sole published ingress (80/443),
  terminates automatic HTTPS for `PYRB_SITE_ADDRESS`, enforces the 1 MiB
  `request_body` limit and security headers, and proxies to private `app:8000`.
- Trusted-proxy contract: app port 8000 is not published; the app runs one
  uvicorn worker (`--workers 1`) on the private Compose network and trusts proxy
  headers only from Caddy's static IP `172.30.0.10` via
  `--forwarded-allow-ips`. No multiple app replicas; scaling still requires
  shared limiter storage and an Accepted ADR.
- `worker.py` is a minimal composition entry: validates production config,
  checks PostgreSQL connectivity, logs startup/shutdown and waits for
  SIGTERM/SIGINT. No outbox/job tables or scheduler are implemented; daily D10
  retention remains the documented operator CLI/cron.
- Operator verification (not run by agent; D11 cannot close locally):
  `python scripts/verify_ingress_limit.py --base-url https://<deployed-domain>`.
  Expected success exit 0 output:
  `http_status=413 host=<host> loopback=False` followed by
  `INGRESS_VERIFIED: the deployed ingress rejected the oversized body.` with
  recording instructions. Application-only 413/422
  (`platform.request_body_too_large`), loopback 413, or no rejection exits 2
  (NOT PROVEN); unreachable exits 1. Record exact command, exit code, output,
  URL, commit and deployed Caddy config with D11 evidence.
- Tests: `tests/architecture/test_deployment_artifacts.py` pins Compose
  service/private-network/single-worker/trusted-Caddy-IP, Caddy 1MiB/HTTPS
  directives, non-root locked Dockerfile, and exact operator verification docs;
  `tests/unit/platform/test_worker_entrypoint.py` covers worker DB check,
  dispose/failure/clean shutdown.
- Additional Render target (2026-12-27): `render.yaml` Blueprint +
  `deploy/render/Caddyfile` + `scripts/render_entrypoint.py` deploy a public
  Caddy web service, private API `pserv`, worker, and private-only PostgreSQL
  17 with Render-managed TLS/private networking. `CF-Connecting-IP` is mapped
  and forwarding headers overwritten by Caddy; API runs as least-privilege
  `pyrb_app` via entrypoint with migrations/role provisioning in `preDeployCommand`.
  Compose remains unchanged. Render default-user `CREATEROLE` and
  `pg_stat_statements` preload/extension behavior are unverified operator
  prerequisites; Render static tests/CI validation do not close D11.
- Live verification remains OPEN until the operator deploys the stack and the
  real public HTTPS probe exits 0. Static artifact tests and CI do not close D11.

## P3.1 procurement contracts and purchase orders (2026-12-21)

- IMPLEMENTED and CI-green; not independently accepted. CI run `50853866212`
  on `dfb510e` passed Python 3.12/3.14 + PostgreSQL 17 (527 unit/architecture,
  446 integration/db, 63 concurrency, 5 legacy-upgrade, 1031/1031 marker-union,
  0 skipped).
- Scope delivered: contracts/contract lines/revisions, purchase orders/order
  lines, explicit lifecycle transitions, controlled amendment snapshots,
  concurrency-safe allocation, atomic document numbering, create idempotency,
  organization/branch/party/product/UoM validation, same-transaction audit, and
  permission-controlled APIs. No receipts, inventory, quality deductions,
  weighbridge, payments, or accounting postings exist.
- Deferred/known limitations: ADR-029 branch-scoped grant provisioning has no
  API, so P3.1 permissions remain organization-scoped while every document
  requires a validated branch_id (same D12 B3 boundary as org warehouses).
  Same-actor create/approve is allowed when both distinct capabilities are held.
  Fiscal periods do not gate commercial commitments (no postings). Product
  packaging bridge conversions are not applied automatically; universal
  dimension factors are snapshotted. Only active goods products are eligible.
- Remaining gate: independent owner review/acceptance before calling P3.1
  complete.

## P3.2 gate entry and weighbridge operations (2026-12-22)

- CI-GREEN after verification audit remediation, independent owner
  review/acceptance pending. CI run `51025806405` on commit `4746ef7` passed
  Python 3.12 and 3.14 / PostgreSQL 17: 542 unit/architecture, 478
  integration/db, 75 concurrency, 5 legacy-upgrade, marker-union gate
  1090/1090 executed, 0 skipped/xfailed (format, lint, mypy, import-linter,
  bandit, dependency audit, least-privilege role probe, fresh/mid-revision/
  populated migrations, OpenAPI export all passed). Migration `0037` seeds 12
  capabilities; registry total 107. Permissions organization-scoped;
  branch-level grant provisioning remains deferred (ADR-029 / D12 B3 boundary).
- Scope delivered: weighbridge stations, gate-entry visit lifecycle,
  procurement reference validation, weighbridge tickets, individual loaded/empty
  measurement events with unit snapshots, canonical KG weights, physical net
  load, controlled reweigh (supersede + reason), finalization locking, voiding
  preserving measurements, replacement ticket linkage, document numbering
  (`GE-`/`WT-`), idempotency, locking/audit, permissions, API schemas/routes,
  bounded operational queries, and DTOs.
- Not implemented (out of scope for P3.2): quality inspection/deductions,
  purchase receipts, inventory movements, lots, payments, AP/GL, tax, hardware
  integration (ANPR/RFID/GPS), workflow engines, fleet management, P3.3/P3.4.
- Central invariant documented: gate entry = visit; weighment = measurement;
  finalized ticket = physical net load; none establishes quality acceptance,
  payable quantity, or inventory ownership.
- Measurement-time policy (documented in module README): `measured_at` may be
  backdated only within the open visit window (at/after gate arrival with 60s
  skew, never future); a reweigh may not precede the measurement it supersedes.
  Violations return `422 procurement.measurement_sequence_invalid`.
- Operational queries: `/gate-entries/incomplete` is fixed (static route declared
  before `{id}`); gate/ticket lists accept repeated `statuses` for on-site /
  awaiting / finalized / voided views. Measurement history and detail are
  bounded (`limit`/`offset`, max 200), never unbounded.
- Audit: gate registration emits both `gate_entry.registered` and
  `gate_entry.arrived`; `audit.event.branch_id` is populated for P3.2 actions.
- Voiding a ticket deactivates its measurement rows (`is_active=false`) while
  preserving history, so voided readings cannot be consumed as active evidence.
- Vehicle identity is locked after weighing starts, so loaded/empty readings
  belong to one documented configuration; one station per ticket and
  cross-station weighing are not supported (documented limitation).
- Branch-level grant provisioning remains deferred (ADR-029 / D12 B3); branch
  agreement between station, gate entry, and ticket is enforced by composite FKs
  and handler checks, but users are not yet restricted to a subset of branches.
- Remaining gate: independent owner review/acceptance before calling P3.2
  complete. Do not begin P3.3 until explicitly instructed.


## P3.3 quality inspection and procurement deductions (2026-12-22)

- CI-GREEN after verification remediation, independent owner review/acceptance
  pending. CI run `51163424450` on commit `92baaae` passed Python 3.12 and 3.14 /
  PostgreSQL 17: 567 unit/architecture, 519 integration/db, 90 concurrency, 5
  legacy-upgrade, marker-union gate 1171/1171 executed, 0 skipped/xfailed
  (format, lint, mypy, import-linter, bandit, dependency audit, least-privilege
  role probe, fresh/mid-revision/populated migrations, OpenAPI export all
  passed). Migrations `0038` (quality tables + 12 organization-scoped
  capabilities; registry total 119), `0039` (designation reason + DB
  immutability/append-only triggers), and `0040` (pre-finalization reinspection
  unique-index predicate) are applied. Migration head is 0040.
- Scope delivered: bounded percentage parameter definitions; versioned quality
  specifications with thresholds and effective dates; versioned typed deduction
  policies (no arbitrary formulas); finalized-ticket eligibility validation;
  reference consistency (supplier/product/contract/PO/line/branch/org); samples
  with explicit designated-sample selection (no automatic averaging);
  append-only observations with controlled supersession; deterministic Decimal
  calculation engine (direct moisture, dry-matter equivalent, impurity
  percentage with explicit basis, fixed mass, packaging tare, no-deduction);
  independent/sequential composition; duplicate-rule prevention;
  reproducible evaluation snapshots; one authoritative decision per ticket;
  acceptance/rejection/conditional acceptance/override controls; reinspection
  chain; voiding; idempotency; lock ordering against P3.2 ticket voiding;
  bounded operational queries; audit/permissions; and P3.4/P3.5 handoff
  boundaries.
- Documented boundaries/omissions: quality inspection and deduction tables live
  in the existing `procurement` module/schema (P0.1 conceptual `weighqc`
  context is not a separate module in this repository; documented architectural
  assumption for review); P3.1 free-text commercial terms are not parsed as
  executable rules (explicit P3.3 contract-scoped specifications bind policy);
  branch-level grant provisioning remains deferred (ADR-029 / D12 B3);
  pre-handler auth/permission denials remain platform access-control handling,
  not P3.3 business-audit events; no purchase receipt/inventory/settlement/
  payable/accounting/hardware/lab integration; P3.4/P3.5 must implement their
  own receiving and settlement transactions using the published decision/
  evaluation handoff contract.
- Bounded-model boundaries (documented in module README): quality observations
  are percentage points only (mass-basis impurity/foreign-material observations
  and percentage/mass conversions are unsupported and rejected); product
  categories are not applied (specs scope by branch/contract/product); packaging
  evidence missing blocks evaluation with 422 rather than inventing a zero
  adjustment; packaging tare is canonical KG per package, not a P2.3 UoM input;
  no automatic separation-of-duties policy beyond dedicated override capability,
  reason, preserved recommendation, approver metadata, and audit trail.
- Scenario tests cover A–R (standard/direct/dry-matter/multi-deduction/
  rejection/missing observation/reinspection/historical policy change/ticket
  voiding/supplier mismatch/cross-organization/multi-product/invalid inputs/
  concurrent finalization/correction/evaluation race/idempotent retry/packaging
  duplicate/zero-deduction acceptance), authorization/isolation, audit, bounded
  queries, and PostgreSQL concurrency. PostgreSQL evidence is CI-authoritative;
  local Termux has no PostgreSQL.


## P3.4 paddy receiving and purchase receipts (2026-12-23)

- CI-GREEN after verification remediation, independent owner review/acceptance
  pending. CI run `51273931076` on commit `032eb5f` passed Python 3.12 and 3.14 /
  PostgreSQL 17: 584 unit/architecture, 547 integration/db, 99 concurrency, 5
  legacy-upgrade, marker-union gate 1225/1225 executed, 0 skipped/xfailed.
  Migrations `0041` (inventory receiving subset + purchase receipts +
  permissions/immutability guards), `0042` (one active receipt per gate entry),
  and `0043` (destination/branch and owner/custody DB guards). Migration head is
  0043.
- Scope delivered: draft/post/cancel/reverse purchase receipt lifecycle;
  explicit destination warehouse/location validation; commitment/supplier/
  material/branch/status/remaining-quantity/tolerance validation; finalized
  ticket and authoritative accepted/conditionally-accepted quality decision
  validation; one lot per receipt (`LOT-PR-...`); authoritative inventory
  transaction/movement/balance posting through the inventory module facade in
  the same transaction; compensating reversal with availability/reservation
  protection; duplicate prevention via partial unique indexes, unique movement
  source keys, row locks, and idempotency keys; received-quantity progress on
  contract/PO line views; strict request schemas; permissions; same-transaction
  audit events; and bounded receipt queries.
- Quantity semantics: `physical_quantity = inventory_quantity` = canonical KG
  ticket net load; `quality_adjusted_quantity` from the pinned P3.3 evaluation
  is preserved separately in the receipt snapshot and never reduces physical
  stock. No P3.3 deduction is recalculated at receiving.
- Documented boundaries: inventory module is the minimal approved receiving/
  reversal subset (no issues, transfers, reservations, counts, adjustments,
  production, or valuation); partial receipt of one physical load is unsupported
  (one active receipt per ticket/authoritative decision; multiple deliveries per
  commitment are supported); PO line receipts are capped at strict ordered
  quantity converted by snapshot factor while contract-line tolerance uses the
  approved P3.1 field (both enforced when both lines exist); `stage_code='paddy'`
  and `condition_code='unrestricted'` are used; branch-level grant provisioning
  remains deferred (ADR-029 / D12 B3); pre-handler auth denials remain platform
  access-control events; no P3.5 settlement/payment/AP/GL/tax/sales/production
  implemented.
- Verification remediation findings P3.4-V1..V9 fixed (see `REMEDIATION.md`):
  gate-level active receipt guard; gate expected product revalidation; draft
  receipt-date contract-window validation; DB destination/branch and
  owner/custody guards; receipt lot/movement trace + reverse filters; commitment
  cancellation guards; computed source-evidence invalidity fields; inventory
  ledger verify/rebuild; expanded integration/concurrency coverage.
- Required next evidence: independent owner review/acceptance remains pending;
  CI evidence for head 032eb5f is recorded above and in `REMEDIATION.md`
  (migration 0043 fresh/downgrade/upgrade/populated paths, least-privilege
  provisioning, schema parity, integration, concurrency, and marker-union gate
  all passed in run 51273931076).


## P3.5 procurement reconciliation and settlement preparation (2026-12-23)

- Implemented locally on top of P3.1-P3.4 with migrations `0044`
  (`0044_procurement_reconciliation_settlement.py`) and `0045`
  (`0045_procurement_reconciliation_scope_uniqueness.py`). Migration head is
  0045; permission registry 135 (10 new org-scoped reconciliation/settlement
  capabilities).
- Reconciliation scope is one purchase order or direct-contract receipts;
  physical/inventory/commercial quantities remain distinct; P3.1 price snapshots
  and P3.3 quality-adjusted snapshots are consumed exactly once; discrepancies
  (info/warning/blocking) support explicit resolution with reason/actor/evidence;
  calculation snapshots are immutable/versioned; approval rejects stale source
  evidence and open blocking discrepancies; settlement preparation is idempotent,
  proposed-only, cancellable, and linked to the approved snapshot; supplier
  summary groups by currency and reports actual payments as not implemented.
- CI-GREEN after P3.5-V1..V8 verification remediation; independent owner
  review/acceptance pending. CI run `51382650400` on commit `82ddbe6` passed
  Python 3.12 and 3.14 / PostgreSQL 17: 608 unit/architecture, 565
  integration/db, 108 concurrency, 5 legacy-upgrade, marker-union gate 1276/1276
  executed, 0 skipped/xfailed; migrations 0044-0048 fresh/downgrade/upgrade/
  populated paths, least-privilege provisioning, schema parity, rollback/auth/
  tenant/concurrency tests all passed. Evidence recorded in `REMEDIATION.md`
  and project docs.
- Documented boundaries: no payment execution/AP/GL/tax/valuation/sales/Phase 4;
  no invented commercial adjustments or tax rates; tax handling (tax data
  snapshots, withholding classification/rates, filing/remittance) is recorded
  as a future accounting/tax integration requirement with no tax inferred or
  subtracted from supplier payable; branch-level grant provisioning deferred
  (ADR-029 / D12 B3); no separation-of-duties rule in P1.2.
