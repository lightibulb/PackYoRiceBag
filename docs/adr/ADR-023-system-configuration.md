# ADR-023: Typed, Scoped System Configuration

Status: Accepted (owner remediation directive, 2026-12-09; see ADR-026)
Date: 2026-12-06
Phase: P1.5
Relates to: P0.2 D7 (platform allowlist), P0.2 D6 (dependency direction),
ADR-020 (platform capability prefix), P1.4 (audit).

## Context

The ERP serves multiple independent organizations with potentially different
operational settings. Configuration must be typed, validated, scoped, authorized,
auditable, and safe to evolve. Deployment configuration already exists as
`pyrb/config.py` (PYRB_-prefixed environment settings) and is a separate concern.

## Decisions

1. Setting DEFINITIONS live in a typed code registry
   (`config/application/registry.py`). Only VALUES are persisted
   (`config.setting_value`). One source of truth for keys, types, defaults, and
   allowed scopes; definitions evolve in code without migrating values.

2. Three scopes: `system`, `organization`, `branch`. Each definition declares
   `allowed_scopes`. A key that does not permit branch scope can never be overridden
   at branch scope, and the resolver will not read a branch row for it even if one
   exists.

3. Precedence: branch -> organization -> system -> code default, restricted to the
   key's allowed scopes. The resolver returns the effective value AND its source
   scope AND the row version, so callers can distinguish an override from a default.

4. Optimistic concurrency via a `version` column. Creating a row requires
   `expected_version=None`; updating requires the current version. Mismatches fail
   with `config.version_conflict`. Two administrators cannot silently overwrite each
   other.

5. Configuration history is P1.4 AUDIT ONLY. No dedicated history table. Duplicating
   history in two places would create two sources of truth.

6. NO caching. Direct database-backed resolution. Correctness before premature
   optimization; no cross-tenant cache-leak surface is introduced.

7. Branch-in-organization integrity is enforced by the composite foreign key
   `fk_config_setting_value_branch_org`, not by an application pre-check. That
   specific violation is translated to `config.branch_not_in_organization` (422) so
   it is never misreported as a version conflict. `config` performs NO cross-module
   table reads.

8. Sensitive values are supported by the registry (`sensitive` flag), redacted at the
   API boundary and in audit metadata. NO P1.5 key is marked sensitive. No encryption
   or key-management framework is invented; deployment secrets remain in
   `pyrb/config.py` under the approved deployment policy.

9. System-scope permissions reuse the `iam:platform.` prefix
   (`iam:platform.system_config.read` / `.update`) because ADR-020's
   `is_platform_code()` recognizes only that prefix. This reuses the enforced
   platform-authorization machinery instead of creating a parallel framework.
   The `iam` prefix on a configuration capability is a DECLARED NAMING ODDITY.

10. A dedicated `modules/config/` module is created rather than `platform/settings`.
    P0.2 D7 lists `platform/settings`, but platform code cannot import `iam`
    authorization (dependency direction), and business configuration is
    organization-scoped. `platform/settings` is read as DEPLOYMENT settings, already
    satisfied by `pyrb/config.py`. THIS IS A DECLARED DEVIATION requiring owner
    ratification, and `config` is not in the approved fourteen-module tree.

## Initial catalogue and provisional values

| Key | Type | Allowed scopes | Default | Status |
|---|---|---|---|---|
| org.default_timezone | string | system, org, branch | "UTC" | safe universal default |
| org.default_currency | enum(7) | system, org, branch | NONE (explicit unset) | [A] currency list provisional |
| org.date_format | string pattern | system, org | "YYYY-MM-DD" | safe |
| org.default_unit | enum(5) | system, org | "kg" | display preference only |
| org.locale | string | system, org | "en-PK" | [A] Pakistani assumption — see below |

FINDING AGAINST THIS IMPLEMENTATION: `org.locale` defaults to `"en-PK"`. The P1.5
brief forbids hardcoding Pakistani business assumptions into the global system.
This default should be ratified by the owner or changed to a neutral value.

`org.default_currency` accepts only PKR, USD, EUR, GBP, AED, INR, CNY. That enum is a
PROVISIONAL constraint, not authoritative ISO 4217 validation.

`org.default_unit` accepts kg, g, maund, quintal, tonne as a DISPLAY PREFERENCE.
It defines no conversion semantics. Maund is NOT treated as a fixed mass; the
unit-of-measure conversion engine is explicitly out of scope.

## Consequences

- Unknown keys raise `config.key_unknown`; they never become arbitrary settings.
- A key with no stored value and no default raises `config.key_unset` rather than
  inventing a value.
- Writes are atomic with their audit event under P1.4's same-transaction policy.
- No tax rates, withholding rates, exemptions, or statutory classifications are
  introduced.

## Verification required

`backend/tests/integration/config/` must pass on PostgreSQL 17. Three code paths
added during the Batch 4 remediation still lack tests: the branch-FK error
translation, `handle_set_system_value`, and the `/effective` endpoint.
