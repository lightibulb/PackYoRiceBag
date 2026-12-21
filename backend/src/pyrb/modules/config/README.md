# config module charter

Profile: lean (application + infrastructure + api; no domain layer). Schema: `config`.
Owns: SettingValue. Depends on: iam (authorization), org (organization/branch FKs).
Must never modify: deployment settings (`pyrb/config.py`), any business record.

NOT in the approved P0.2 D2/D4 fourteen-module tree. Created under ADR-023 decision 10,
which is Proposed and requires owner ratification. `platform/settings` from P0.2 D7 is
read as DEPLOYMENT settings, already satisfied by `pyrb/config.py`.

## Public interface

- `application.resolver.resolve(session, key, org_id, branch_id=None)`
- `application.registry.get` / `definitions` / `register`
- `application.queries.list_stored_values` / `list_effective` / `value_view`
- `application.commands.settings.handle_set_value`
- `application.commands.settings.handle_reset_value`
- `application.commands.settings.handle_set_system_value`

## Scope and precedence (ADR-023)

`branch -> organization -> system -> code default`, restricted to each key's
`allowed_scopes`. A key that disallows branch scope never reads a branch row.
Resolution returns value, source scope, and row version.

Definitions live in code; only values are persisted. Unknown keys raise
`config.key_unknown`; unset keys with no default raise `config.key_unset`.

## Initial catalogue

| Key | Type | Scopes | Default |
|---|---|---|---|
| org.default_timezone | string | system, org, branch | "UTC" |
| org.default_currency | enum | system, org, branch | none (explicit unset) |
| org.date_format | pattern | system, org | "YYYY-MM-DD" |
| org.default_unit | enum | system, org | "kg" |
| org.locale | string | system, org | "en-PK" [A] provisional |

`org.default_unit` is a DISPLAY PREFERENCE with no conversion semantics. Maund is not
treated as a fixed mass. `org.default_currency`'s seven-value enum is provisional, not
authoritative ISO 4217 validation. `org.locale="en-PK"` is a flagged Pakistani
assumption pending owner decision.

## Integrity and concurrency

- Composite FK `fk_config_setting_value_branch_org` enforces branch-in-organization at
  the DATABASE layer. No cross-module table read from `config`.
- Optimistic concurrency via `version`; `expected_version=None` for create.
- Writes are atomic with their P1.4 audit event. No caching.

## Error codes

| Code | HTTP | Meaning |
|---|---|---|
| config.key_unknown | 404 | key not registered, or no row to reset |
| config.key_unset | 404 | no stored value and no default |
| config.scope_not_allowed | 400 | key does not permit this scope |
| config.invalid_value | 422 | type or validation rule violated |
| config.version_conflict | 409 | concurrent modification; refresh and retry |
| config.branch_not_in_organization | 422 | composite-FK violation |

## Known gaps

- No key is marked `sensitive`; the redaction plumbing is untested against a real
  sensitive key.
- No encryption or secret-management integration. Deployment secrets stay in
  `pyrb/config.py`, not in `config.setting_value`.
- Workstream 3 review (2026-12-21): all registered keys are non-sensitive scalar
  strings and app writes reject non-scalar JSON, so `pyrb_report` may keep
  SELECT on `config.setting_value` while that remains true. JSONB can still hold
  arbitrary JSON via direct database writes or future definitions, and
  `sensitive` redaction is API/audit-only, not a database grant. Adding any
  sensitive key requires removing the reporting table grant or replacing it with
  a safe view/projection first; a unit guardrail in
  `tests/unit/iam/test_provision_ci_roles.py` enforces that.
- Three paths lack tests: branch-FK error translation, `handle_set_system_value`,
  and `GET /api/v1/config/effective`.

## Reconciliation (Batch L, 2026-12-09)

- `org.locale` default is **"en"** (neutral). The earlier `"en-PK"` was a
  Pakistani assumption the brief forbids; resolved by Batch F.
- `org.default_timezone` is validated against the **IANA** database via `zoneinfo`;
  `tzdata` is a declared dependency. `org.locale` is validated for **RFC 5646
  well-formedness** with canonical case. LIMITATION: registry membership is NOT
  verified, so `"zz-ZZ"` is accepted. Recorded, not hidden.
- The three previously untested paths now have regressions: branch-FK error
  translation, `handle_set_system_value`, and the effective-catalogue path.
- ADR-023 is **Accepted** (owner directive 2026-12-09).

Additional error codes: `config.branch_not_found` (404), `config.branch_inactive`
(409). An invalid or foreign `branch_id` is rejected; it never widens into
organization/system/default resolution.

Authorization: one policy module is shared by the edge and the application layer.
**No inheritance** — organization capabilities do not confer branch capabilities.

Audit actions `config.value.updated` and `config.value.reset` are declared in the
central catalogue (Batch M); the module-level `ACTION_*` names are aliases.

## P1R-2 (2026-12-10)
Locale validator implements the COMPLETE RFC 5646 well-formedness grammar
(extlang, grandfathered, duplicate singleton/variant rejection). Registry
validity still NOT claimed. en-USA is well-formed-unregistered (contract
correction). /config/keys now requires authentication. Org/branch writes
require an active organization (ADR-028).
