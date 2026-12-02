# D16. AI Coding-Agent Quality Contract

## Obligations (binding, extends P0.2 D13)
1 Inspect the target module and its README before changing it.
2 Read relevant P0.1/P0.2/P0.3 sections and this P0.4 catalogue.
3 Identify which business invariants the change touches (list them explicitly).
4 Write or update tests ALONGSIDE implementation; failing-first for defects.
5 Execute the relevant suite; execute mandatory broader checks for touched areas.
6 Report EXACT commands executed and their ACTUAL output summary.
7 Report failures honestly, including tests not run and why.
8 Never weaken a test, delete an assertion, loosen a tolerance, or add skip/xfail to obtain green.
9 Never mock PG semantics, the ledger, or the module under test.
10 Never claim a test passed without execution evidence.
11 Avoid unrelated modifications; no opportunistic refactors outside scope.
12 Update docs when behaviour, facade, error codes, or policies change.
13 Preserve accepted ADRs; propose an ADR instead of silently redesigning.
14 Never invent business policy values; build the configuration seam and stop [O].
15 Never self-certify: AI-generated code requires the independent audit below.

## Standard implementation handoff report (mandatory)
    ## Implementation Report - <task>
    Assigned task:
    Scope completed:
    Files created (full list):
    Files modified (full list):
    Architectural decisions followed (ADR / spec refs):
    Business invariants affected:
    Tests added or changed (paths + what each proves):
    Exact commands executed:
    Test results (counts, failures, durations):
    Tests NOT executed + reason (e.g. CI-only in Termux):
    CI results (run id / status, or "not yet pushed"):
    Known failures (exact output):
    Unresolved assumptions [A] / open policies [O] (R-xx refs):
    Security implications:
    Remaining work / next concrete step:

## Independent AI-generated code audit (no self-certification)
A reviewer (human, or a SEPARATE agent session with no authorship context) verifies:
| Dimension | Verification method |
|---|---|
| correctness | run the invariant tests; recompute expected values independently |
| domain compliance | check D8 catalogue items for touched module; confirm ownership boundaries |
| database integrity | confirm constraints/triggers exercised on real PG; attempt violation directly |
| transaction safety | inject mid-operation failure; confirm full rollback; run relevant D7 scenario |
| security | run negative-authorization and SoD tests; check never-logged list |
| maintainability | naming, layering, file cohesion, no new abstraction without need |
| test quality | assertions independent of implementation; no tautological tests; no over-mocking |
| regression risk | identify untouched-but-affected paths; require tests there too |
The generating agent's explanation is NOT evidence. Only executed results and inspected diffs count.
