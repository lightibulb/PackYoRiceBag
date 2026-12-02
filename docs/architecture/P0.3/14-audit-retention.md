# D14. Audit, History and Retention Strategy

## Audit architecture
platform.audit_log (append-only): actor_id, action, occurred_at TIMESTAMPTZ, org_id, branch_id,
affected schema/table/record_id (no FK — documented exception), source_doc_ref, correlation_id,
request_id, previous/new values JSONB with sensitive-field masking. Written IN the business transaction.
Protected: INSERT+SELECT grants only; no UPDATE/DELETE. Sensitive data minimized; never log credentials.

## Four distinct artifacts
| Artifact | Purpose | Mutable | Retention |
|---|---|---|---|
| operational logs | diagnostics | rotatable | short (30d [A]) |
| business audit log | who/what/when | never | >=7y [A, O R-18] |
| inventory movement ledger | stock truth | never (compensating only) | permanent |
| financial ledger | money truth | never (reversal only) | permanent |

## Historical data policy
Posted documents immutable; cancelled documents retained; reversals linked; superseded values via
effective-dated tables (tax_rule, policy, party terms). Master data changes do NOT alter history:
posted documents snapshot relevant values at posting (party name/address, product description, UoM
factor, tax rate, policy version). Reference data changes effective-dated; product variant identity
stable; descriptive attributes snapshotted on doc lines. Party changes snapshot name/address.
Tax rule changes versioned; doc stores tax_rule_version_id.

## Retention and archival
Configurable retention policy per artifact class. Statutory periods [O R-18] — do NOT invent Pakistani
legal requirements. Provisional placeholders: accounting/audit >=7y [A]; tax docs per legal memo [O];
weighbridge/quality per operational need [A]; attachments retained with parent doc; app logs 30d [A].
Archival: never delete posted history before legal clearance; cold storage with restore path; yearly
partitioning for ledgers/audit later. Retention jobs are advisory; deletion requires explicit approval.
