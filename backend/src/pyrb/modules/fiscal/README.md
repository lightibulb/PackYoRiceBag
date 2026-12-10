# fiscal module charter

Profile: domain + application + infrastructure + api. Schema: `fiscal`.
Owns: FiscalYear, FiscalPeriod. Depends on: iam (authorization), org (organization FK).
Must never modify: any business ledger, inventory, or accounting record.

NOT in the approved P0.2 D2/D4 fourteen-module tree. Created under ADR-022 decision 12,
which is Proposed and requires owner ratification.

## Public interface

- `application.policy.resolve_for_date(session, org_id, on_date, lock=False)`
- `application.policy.require_open_period(session, org_id, on_date, lock=False)`
- `application.commands.years.handle_create_fiscal_year`
- `application.commands.periods.handle_create_period`
- `application.commands.periods.handle_generate_periods`
- `application.commands.periods.handle_close_period`
- `application.commands.periods.handle_reopen_period`
- `application.preclose.register_validator` (extension point for future modules)
- `application.queries.list_years` / `list_periods_in_year`

## Date convention (ADR-022 D2)

Every interval is HALF-OPEN `[start_date, end_date)`. `end_date` is EXCLUSIVE.
July 2026 is `2026-07-01 -> 2026-08-01`. Applied identically in DB, domain, and API.

## Lifecycle

Statuses: `open`, `closed`. Reopening is a transition recorded via `reopened_at`,
`reopened_by_id`, `reopen_reason` plus an audit event; prior `closed_at`/`closed_by_id`
are preserved. Close and reopen are idempotent no-ops in the target state and emit no
duplicate audit event.

## Concurrency (ADR-022 D4/D5)

- Period writes: `SELECT ... FOR UPDATE` on the parent `fiscal_year`, then in-lock
  overlap validation.
- Year writes: `pg_advisory_xact_lock` keyed by organization (declared ADR-009 deviation).
- Date-policy readers may take `FOR SHARE` via `lock=True`, which blocks a concurrent close.
- Every locking read uses `populate_existing=True`; without it the post-lock predicate
  re-check would read a stale identity-map copy.

## Error codes

| Code | HTTP | Meaning |
|---|---|---|
| fiscal.invalid_date_boundary | 400 | start >= end, or period outside year |
| fiscal.invalid_period_type | 400 | unsupported period type |
| fiscal.invalid_label | 400 | empty label |
| fiscal.reopen_reason_required | 400 | reopen without written justification |
| fiscal.year_not_found | 404 | year absent or foreign to this organization |
| fiscal.period_not_found | 404 | period absent or foreign to this organization |
| fiscal.period_overlap | 409 | overlapping period in the same year |
| fiscal.year_overlap | 409 | overlapping year in the same organization |
| fiscal.period_coverage_incomplete | 409 | generated coverage has a gap |
| fiscal.invalid_period_sequence | 409 | sequences not contiguous from 1 |
| fiscal.periods_already_exist | 409 | generation refused on a non-empty year |
| fiscal.invalid_period_state | 409 | operation not permitted in current state |
| fiscal.period_closed | 409 | transaction date falls in a closed period |
| fiscal.date_not_covered | 409 | no period covers the date |
| fiscal.ambiguous_period | 409 | more than one period covers the date (integrity failure) |
| fiscal.pre_close_blocked | 409 | a registered pre-close validator objected |

## Known gaps

- Zero pre-close validators are registered. Closing records
  `pre_close_validators: []` — no reconciliation is claimed.
- Command handlers return ORM objects; routes convert via `application.queries`.
  Full DTO-only command returns is a later refinement.

## Reconciliation (Batch L, 2026-12-09)

ADR-022 is **Accepted** (owner directive 2026-12-09).

Batch G additions:

- `fiscal:years.close` capability (migration 0019) and
  `handle_close_fiscal_year`. A year closes only when every period is closed;
  a zero-period year may close. Closing is idempotent and emits no duplicate audit.
- A **closed year rejects new or reopened periods**.
- `period_type` is validated at the command boundary, so an invalid value never
  falls through to a database CHECK disguised as an IAM conflict.
- Only known uniqueness constraints map to domain conflicts; any other integrity
  failure is re-raised so it stays observable.

Additional error codes: `fiscal.year_closed`, `fiscal.open_periods_exist`,
`fiscal.year_label_conflict`, `fiscal.period_conflict` (all 409).

Year **reopen is deliberately not implemented**: it needs a policy decision about
whether closed periods reopen with it.

## P1R-2 (2026-12-10)
Year/period create/generate/reopen require an active organization; CLOSE
operations remain available on inactive organizations (ADR-028 exemption).
