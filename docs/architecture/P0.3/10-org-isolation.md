# D10. Organization Isolation Strategy

## Representation
Org-scoped tables: org_id NOT NULL. Branch-scoped: branch_id NOT NULL + composite FK to branch(org_id,id).
Global tables (iam.user, permission catalog) have no org_id; membership is org-scoped. Platform tables
carry org context where applicable (idempotency, audit, outbox).

## Mechanisms
| Mechanism | Initial? | Role |
|---|---|---|
| explicit org_id/branch_id | YES | baseline ownership |
| composite FKs (org_id, parent_id) -> (org_id, id) | YES | DB-level cross-org reference prevention |
| application authorization (branch-scoped grants) | YES | primary access enforcement (ADR-014) |
| PostgreSQL RLS | NO (deferred) | future defense-in-depth |
| DB-per-org | NO | ops cost unjustified |

Adding org_id alone does NOT guarantee isolation. Composite FKs prevent cross-org REFERENCES; app
authorization prevents cross-org ACCESS. Both required. Negative-authorization tests mandatory.

## If RLS is adopted later (deferred)
- SET LOCAL app.org_id per transaction (transaction-scoped settings reset at txn end) [V: PG SET LOCAL].
- Connection pooling: transaction pooling breaks session-level settings; use SET LOCAL, not SET SESSION.
- Background workers: set org context per job from job payload; never run without context.
- Administrative operations: dedicated bypass role with audit; never silent superuser.
- Database roles: RLS applies to non-owner roles; owner bypasses unless FORCE ROW LEVEL SECURITY.
- Testing: RLS policies tested with real PG, multiple roles, pooled connections.
Cite: PG 17 Row Security Policies; SET LOCAL; CREATE POLICY.

## Cross-organization references
Rejected by composite FKs. Cross-branch within same org allowed only via explicit transfer documents.
Cross-org reporting requires explicit admin permission + scoped query; never implicit join across orgs.

## P1 remediation note (2026-12-07)

Organization isolation is implemented and tested. Branch-level authorization is
formally deferred by ADR-025. Branch_id filters are not security boundaries in
Phase 1. Branch-sensitive business modules must not proceed until branch grants,
branch-aware context, and negative cross-branch tests exist.
