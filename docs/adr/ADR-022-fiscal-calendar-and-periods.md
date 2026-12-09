# ADR-022: Fiscal Calendar and Period Model

Status: Accepted (owner remediation directive, 2026-12-09; see ADR-026)
Date: 2026-12-06
Phase: P1.5
Relates to: P0.1 D8 (production/costing), P0.3 D8 (financial persistence),
ADR-009 (locking), ADR-019/020/021 (organization scoping).

## Context

Future procurement, inventory, production, sales, and accounting modules need a
reliable answer to "may a transaction dated D be recorded in organization O".
P1.5 must supply that foundation without implementing any accounting logic.

The approved P0.2 D2/D4 module tree lists fourteen modules and does NOT include a
`fiscal` module. Fiscal-period control could instead live inside `finance`.

## Decisions

1. NO separate fiscal-calendar entity. `fiscal.fiscal_year` references
   `org.organization` directly. One implicit calendar per organization. Multiple
   calendars per organization are not supported and are not needed by any approved
   requirement.

2. HALF-OPEN date intervals `[start_date, end_date)` everywhere: database, domain,
   and API. `end_date` is EXCLUSIVE. A period covering July 2026 is
   2026-07-01 -> 2026-08-01. This convention is applied uniformly; mixing inclusive
   and exclusive bounds across layers is prohibited.

3. Period statuses are `open` and `closed` ONLY. No FUTURE, LOCKED, or REOPENED
   states. A future period is an open period whose dates have not arrived; reopening
   is a TRANSITION recorded via `reopened_at`, `reopened_by_id`, `reopen_reason`, and
   an audit event, not a distinct state.

4. Overlap prevention uses a lock on the parent `fiscal.fiscal_year` row
   (SELECT ... FOR UPDATE with populate_existing), followed by in-lock validation.
   No btree_gist extension and no exclusion constraint are introduced. No global
   SERIALIZABLE isolation.

5. Fiscal-YEAR overlap prevention uses a transaction-scoped advisory lock
   `pg_advisory_xact_lock(hashtext('fiscal.year:<org_id>')::bigint)`. The parent row
   lives in `org.organization`, another module's schema; a conventional row lock
   would require a cross-module infrastructure import, which P0.2 D6 forbids.
   THIS IS A DECLARED DEVIATION from ADR-009's ordered-row-lock convention.
   Advisory locks are transaction-scoped and auto-released. Hash collisions cause
   extra serialization, never a correctness loss.

6. Gaps are permitted at the database level. Continuous gap-free coverage is
   guaranteed for GENERATED periods by construction and validated in-lock. Manually
   created periods may leave gaps; the date-policy service reports uncovered dates
   explicitly rather than guessing.

7. Generation refuses a fiscal year that already has periods
   (`fiscal.periods_already_exist`). It never silently regenerates.

8. Reopening IS supported. It requires the distinct `fiscal:periods.reopen`
   capability and a non-empty written reason. It PRESERVES `closed_at` and
   `closed_by_id` so the prior closure remains interpretable.

9. Closing and reopening are IDEMPOTENT no-ops when the period is already in the
   target state. No state mutation and NO duplicate audit event are produced.

10. Pre-close validation is an explicit extension point
    (`fiscal/application/preclose.py`). P1.5 ships ZERO validators because the
    modules that would supply reconciliation checks do not exist. With zero
    validators, closing proceeds and the audit metadata records
    `pre_close_validators: []`. That is an honest statement that no reconciliation
    ran; it is NOT a fabricated successful reconciliation.

11. Closed-period immutability is enforced by a DATABASE trigger
    `tg_fiscal_period_immutable`: `organization_id` and `fiscal_year_id` are always
    immutable; `start_date`, `end_date`, `sequence`, `label` are immutable once
    status is `closed`. Status transitions remain permitted so reopening works.

12. A dedicated `modules/fiscal/` module is created with a `domain/` layer for pure
    date rules. THIS IS A DECLARED DEVIATION from the approved fourteen-module tree
    and requires owner ratification. Rationale: fiscal-period control is consumed by
    procurement, inventory, production, sales, AND finance; placing it inside
    `finance` would make every other module depend on finance.

## Consequences

- Future modules call `policy.require_open_period(session, org_id=..., on_date=...)`.
  Passing `lock=True` takes FOR SHARE on the matched period row, which conflicts with
  a concurrent close's FOR UPDATE, giving a real guarantee rather than a stale read.
- Ambiguous date matches raise `fiscal.ambiguous_period` (an integrity failure), never
  a silently chosen period.
- API consumers MUST be told `end_date` is exclusive. This is a contract detail, not
  an implementation detail.
- No accounting, tax, FX, or unit-conversion logic is introduced.

## Verification required

Integration and concurrency suites under `backend/tests/integration/fiscal/` and
`backend/tests/concurrency/test_fiscal_concurrency.py` must pass on PostgreSQL 17
before any business module depends on this foundation.
