# D17. Defect and Quality Management

## Severity
| Level | Examples | Response |
|---|---|---|
| Critical | financial imbalance; inventory corruption; unauthorized cross-org access; duplicate financial posting; silent modification of posted records; incorrect ownership recognition (custody valued as owned) | stop release; fix + regression test + audit of affected history before any deploy |
| High | wrong deduction under a valid policy; reservation over-allocation; flaky invariant test; migration data loss risk; authz gap within an org | fix before next release; regression test mandatory |
| Medium | incorrect report aggregation; UI state bug; non-critical validation gap | scheduled fix; test added |
| Low | cosmetic, copy, minor formatting | backlog |

Defect lifecycle: record (repro steps, expected vs actual, invariant violated, severity, module) ->
reproduce with a failing test -> fix -> verify test passes -> independent audit if Critical/High ->
close with reference to the regression test and any data-correction document. Defects are logged in
docs/project/OPEN-ISSUES.md referencing P0.1 R-xx ids where applicable (no duplicate sources of truth).

## Coverage policy (provisional, not proof)
- Domain layer + platform pure: >= 90% line AND branch [A].
- Critical paths (inventory posting, costing, journal posting, reservations, org scoping):
  invariant-complete — every D7/D8 item for that path has an explicit test; percentage is secondary.
- Overall repo coverage is reported, never used as a gate on its own.
- Mutation testing deferred (D3); revisit for finance/costing if defects escape repeatedly.
Coverage cannot prove commercial or accounting policy validity — those need validated vectors [O].

## Regression policy
Every defect becomes a permanent test at the correct layer (unit for math, integration for DB,
concurrency for races, E2E only for journey-level breaks). Expected values established independently
(golden vector or hand computation), never copied from current implementation output.

## Test suite maintenance
Prevent: slow accumulation (budget: unit suite < 60s, full local subset < 10 min [A]); duplicated
tests (search before adding); flakiness (deterministic clock/seeds, no sleeps — use barriers);
brittle implementation coupling (assert outcomes/error codes); excessive mocking (external ports
only); unclear fixtures (factories with intent names); hidden inter-test dependencies (own org/DB).
Refactor tests when fixtures obscure intent; retire a test only when the behaviour it protects is
removed by an approved change, and record the removal reason in the PR.
