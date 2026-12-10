> **SUPERSEDED (2026-12-09, Batch L).** This assessment describes the state at
> P1.5 with migration head 0014 and 43 permission codes. The comprehensive
> remediation (batches A-M) moved the head to 0023 and the registry to 47 codes,
> and cleared the blockers listed in section 22.4. Kept as history. Current state
> lives in STATUS.md only.

# P1 Foundation Completion Assessment

Date: 2026-12-06. Assessor: implementing agent, with NO shell, database, or Git access.
Method: inspection of the uploaded repository snapshot plus owner-reported execution
output captured in the working session.

A green fast subset does NOT establish foundation completeness (P0.4 D15).

## 22.1 P1 completion matrix

| Subpart | Implemented functionality | Tests present | Gate status | Ready for downstream? |
|---|---|---|---|---|
| P1.1 auth/sessions | Argon2id login, PG sessions, HttpOnly SameSite=Lax cookie, CSRF synchronizer, idle+absolute expiry, revocation, rate limit, lockout, require_authenticated | unit (security config, rate limit, ids), integration (auth, session expiry, lockout, bootstrap), concurrency (R3 failed login) | fast subset green; db/concurrency NOT verified here | CONDITIONAL |
| P1.2 users/roles/permissions | users, roles, permissions, role-permission split assign/revoke, membership, grants, platform account lifecycle; R1-R10 remediation | unit (policy, catalogue frozen, ORM metadata), integration (authorization, role commands, membership lifecycle, user lifecycle, scope immutability), architecture | fast subset green; db/concurrency NOT verified here | CONDITIONAL |
| P1.3 org/branch/warehouse | organizations, branches, warehouses; composite warehouse->branch FK; membership org FK closed | integration (tenant isolation, composite FK, membership FK) | NOT verified here | CONDITIONAL |
| P1.4 audit | append-only event table, immutability trigger, redaction, same-transaction + independent recording, org-scoped read API | unit (redaction, event build), integration (transactions, immutability, queries), concurrency | NOT verified here | CONDITIONAL |
| P1.5 fiscal/config | fiscal years/periods, lifecycle, date policy, pre-close extension; typed scoped config, resolver, optimistic concurrency | unit (fiscal rules, labels, preclose, registry, resolver), integration (fiscal lifecycle, config lifecycle/isolation), concurrency (fiscal) | fast subset green; db/concurrency NOT verified here; 3 config paths untested | CONDITIONAL |

Migration chain: 0001 -> 0014, single history, no branches.
Permission codes: 17 iam (frozen) + 2 iam platform + 10 org + 1 audit + 7 fiscal
+ 6 config = 43.

## 22.2 Cross-foundation integration review

| # | Requirement | Assessment |
|---|---|---|
| 1 | Authenticated users operate in validated organization contexts | MET by code: require_authenticated -> Principal; authorize validates membership and returns AuthorizationContext |
| 2 | Permissions evaluated within the correct organization | MET by code: resolve_permissions filters membership.org_id, grant.org_id, role scope, and excludes platform roles/codes |
| 3 | Branches/warehouses correctly associated with organizations | MET at DB layer: fk_warehouse_branch_org composite FK; verified by an authored integration test, NOT executed here |
| 4 | Administrative mutations produce audit events | MET by code for iam, org, fiscal, config. NOT proven by execution here |
| 5 | Audit retrieval respects tenant isolation | MET by code: every query bounded by org_id; get_event_in_org requires both id and org_id. Authored tests not executed here |
| 6 | Fiscal periods organization-scoped | MET at DB layer: fk_fiscal_period_year_org composite FK; every repository method takes org_id |
| 7 | Configuration resolution respects scope and precedence | MET by code and by executed unit tests using a substituted repository. Real-DB precedence NOT executed here |
| 8 | Configuration changes authorized and audited | MET by code; same-transaction audit. NOT executed here |
| 9 | Closed-period state checkable by future modules | MET by code: policy.require_open_period with optional FOR SHARE lock |
| 10 | Migrations consistent and reproducible | UNPROVEN. Chain is structurally single-headed; fresh-DB and upgrade execution not captured here |

Integration gaps found: items 3-8 and 10 rest on authored-but-unexecuted tests in this
session. That is an evidence gap, not a known code defect.

## 22.3 Architecture drift review

| Severity | Finding | Affected files | Issue |
|---|---|---|---|
| HIGH | `fiscal` and `config` are new modules outside the approved fourteen-module tree | backend/src/pyrb/modules/fiscal/, backend/src/pyrb/modules/config/ | P15-02 |
| MEDIUM | Advisory lock instead of ADR-009 row lock for fiscal-year creation | fiscal/infrastructure/repositories.py | P15-03 |
| MEDIUM | org routes bypass the central RFC 9457 handler via HTTPException | org/api/routes.py | P15-10 |
| MEDIUM | `org.locale` default "en-PK" contradicts the no-hardcoded-Pakistan rule | config/application/registry.py | P15-04 |
| MEDIUM | AuditEvent ORM omits the category CHECK constraint | platform/audit/models.py | P15-11 |
| LOW | `iam:platform.system_config.*` naming | config/application/permissions.py | P15-08 |
| LOW | Command handlers return ORM objects upward | org/fiscal/config commands | P15-12 |
| LOW | `auth.account.locked` defined but never emitted | platform/audit/catalogue.py, iam auth_service | P15-13 |
| LOW | Provisional seven-currency enum | config/application/registry.py | P15-05 |

No duplicate identity, organization, membership, authorization, or audit framework was
introduced. No accepted ADR was rewritten. No new third-party dependency was added.
No caching layer, message broker, or policy engine was introduced.

## 22.4 Foundation completion verdict

**FOUNDATION COMPLETE WITH BLOCKERS.**

The core foundation exists and is internally coherent: identity, organization-scoped
authorization, organizational hierarchy, append-only audit, fiscal control, and typed
configuration are all implemented with database-level invariants where appropriate.

Blockers that must clear before P2 business-module implementation:

1. P15-07 — full green CI on Python 3.12 AND 3.14 against PostgreSQL 17, covering
   integration, db, concurrency, and the fresh migration chain 0001 -> 0014.
2. P15-01 / P15-02 — owner ratification of ADR-022 and ADR-023, including the
   module-placement drift.
3. P15-06 — regression tests for the three untested config paths.
4. P15-04 — owner decision on the `org.locale` default.
5. P15-10 — org routes aligned with the central error contract, or an explicit
   accepted deviation.

Until those clear, no subpart may be reported COMPLETE, and P2 must not begin.
