# ADR-028: Inactive-Organization Operation Policy

Status: Accepted (owner P1R-2 directive, 2026-12-10)
Refines: ADR-014, ADR-025, Batch C lifecycle rules.

## Policy table
| Operation category | Inactive organization |
|---|---|
| Operational reads / historical reporting / org audit reads | ALLOW |
| Operational writes (branch/warehouse create+activate, fiscal year/period create/generate/reopen, config org/branch set/reset, user create) | DENY (org.organization_inactive) |
| IAM membership/role/grant GRANTS, role create/update/permission-replace | DENY |
| IAM REVOCATIONS (membership revoke, role revoke, role deactivate) | ALLOW (removing access must never be trapped) |
| Fiscal CLOSEOUT (period close, year close) | ALLOW (closeout must be completable after deactivation) |
| Organization reactivation | Owner/platform DB procedure (no API exists; P1R-C5 remains open) |
| Platform administration | UNAFFECTED (global scope) |

## Enforcement
Central helper iam.application.authorization.require_active_organization,
exported via the iam facade. Takes FOR SHARE on the organization row
(via the org facade locking read) so a concurrent deactivation serializes
with the protected write. Lock order: org.organization FIRST, before
iam.user / iam.membership / iam.role / fiscal rows. Commands are the
enforcement layer; routes cannot bypass it and direct invocation cannot
either. Exemptions are explicit in code comments and tested.

## Verification
tests/integration/test_inactive_org_policy.py (real PostgreSQL).

## Owner ratification
Ratified 2026-12-10T16:43:40Z (commit f04c216a4fee9a18fbf07859880eed083b235819). Self-revocation ban, break-glass flag, and the
inactive-org policy matrix are accepted as implemented and tested.
