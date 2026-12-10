# Project Status

Current phase: **P1 remediation — batches A through M delivered. Acceptance gated on owner actions below.**

Last completed foundation subpart: P1.5 (fiscal + configuration), subsequently
corrected by the comprehensive remediation below.

Current scope: closure. **No P2 business-module work.** ADR-025 blocks
branch-sensitive modules until branch-level authorization exists.

## Migration chain

Single linear history, head **0023**. Fresh-database upgrade, full downgrade to
base, and re-upgrade are exercised in CI, as is an upgrade from a deployed
mid-revision (0010).

## Permission registry

47 registered capabilities: 40 organization-scoped, 7 platform-scoped.
Classification is by code prefix, not owning module.

## Remediation batch register

| Batch | Scope | Verification |
|---|---|---|
| A | Permission registry, bootstrap policy, platform-authority protection | owner-reported CI green |
| B | Session revocation race, canonical lock order, membership/role serialization | owner-reported CI green |
| C | Org lifecycle integrity, ADR-025 branch deferral | owner-reported CI green |
| D | Audit coverage, platform reads, TRUNCATE block, metadata minimization | owner-reported CI green |
| E | Organization provisioning, fresh-install bootstrap | owner-reported CI green |
| F | Config scope policy, IANA/BCP-47 validation, branch-identifier rejection | owner-reported CI green |
| G | Fiscal period-type guard, year close, honest error translation | owner-reported CI green |
| H | role.org_id FK, bidirectional scope CHECK, ORM/schema parity (0020-0023) | owner-reported CI green |
| I | Module facades, owner-only cross-module writes, ADR-026 | owner-reported CI green |
| J | Least-privilege CI roles, marker-union gate, OpenAPI contract | **delivered; CI result not yet captured** |
| K | Org RFC 9457 error contract, typed provisioning schemas | owner-reported CI green |
| L | Documentation reconciliation + anti-drift gate | owner-reported CI green |
| M | Adversarial sweeps, error-taxonomy + audit-action gates | owner-reported CI green |

**Verification honesty.** The authoring agent has no shell, no PostgreSQL and no
Git access. Every "owner-reported CI green" above is the operator's report, not
an execution the agent performed. No batch is claimed verified on the agent's
own evidence.

## Open blockers before P2

- ADR-025: branch-level authorization is **not implemented**. Branch-sensitive
  business modules remain blocked.
- ADR-016 remains Proposed (platform observability allowlist).
- J verification pending; `requirements.lock` still absent (ENV-04).
- Actions pinned to major tags, not commit SHAs.

## Environment

Termux, Python 3.14.10. PostgreSQL absent locally; CI is authoritative.
Run mypy as `python -m mypy` from inside `backend/` with **no path argument**.
Local mypy reports four argon2-absence errors; argon2-cffi is installed in CI.

Next task: owner actions only — generate and commit `requirements.lock` under
Python 3.12; pin CI actions to verified SHAs; decide P1R-L9 (/config/keys) and
P1R-B5a (revoke idempotency); ratify or reject ADR-016.
