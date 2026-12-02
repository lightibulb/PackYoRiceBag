# D18. Testing and CI Architecture Decision Records

## ADR-QA-001 pytest + real PostgreSQL as the invariant backbone
Status: Accepted.
Context: P0.1/P0.2/P0.3 mandate real PG for constraints, triggers, locking, migrations.
Options: SQLite/mocked sessions; testcontainers; PG service container + native local cluster.
Decision: pytest with real PG everywhere integrity is asserted; SQLite forbidden for invariants;
CI uses a PG service at the pinned major; Termux uses a native cluster.
Rationale: only real PG proves deferred triggers, row locks, composite FKs, isolation behaviour.
Consequences: slower than mocks; requires PG locally; honest local/CI split.
Risks: contributors skipping DB tests -> final gate asserts mandatory markers ran.
Revisit: never for invariant classes; tooling may change.

## ADR-QA-002 Genuine concurrency testing as an acceptance gate
Status: Accepted (gate for ADR-009/DB-009).
Context: reservations, issues, shared consumption, duplicate posting, period close races.
Options: sequential pseudo-tests; property simulation; real multi-connection races.
Decision: multi-connection/threaded scenarios A-G with barriers, repeats, timeouts, ledger/journal
assertions; sequential fake tests rejected in review.
Rationale: locking correctness cannot be proven sequentially.
Consequences: longer CI tail; isolated DBs per scenario.
Risks: intermittent ordering -> repeat N and archive failures as regressions.
Revisit: if SERIALIZABLE is later adopted, extend scenarios for 40001 retry.

## ADR-QA-003 Property-based testing with hypothesis
Status: Accepted.
Context: decimal math, mass balance, allocation, movement sequences.
Options: example-only; exhaustive; property-based.
Decision: hypothesis with fixed CI seeds for listed invariants plus explicit boundary sets.
Rationale: finds decimal/rounding/sequence defects examples miss.
Consequences: failure examples archived as permanent regressions.
Risks: flaky generation if unbounded -> constrained strategies, fixed profiles.
Revisit: expand to costing once policies validated.

## ADR-QA-004 Golden vectors with provenance
Status: Accepted.
Context: math vs commercial vs accounting vs display correctness must not be conflated.
Options: implementation-derived expectations; independent vectors.
Decision: independently computed vectors with policy assumptions, precision, rounding, source,
approval_status; unvalidated ones assert mechanics only.
Rationale: prevents codifying invented business rules as truth.
Consequences: vector review is part of code review.
Risks: stale assumptions -> promotion requires dated source + OPEN-ISSUES update.
Revisit: on each validated policy (R-01..R-10, R-21).

## ADR-QA-005 Playwright E2E limited to six journeys, CI-only
Status: Accepted.
Context: Termux cannot run browsers [V]; browser tests are slow and brittle.
Options: broad E2E; none; narrow critical journeys.
Decision: six workflows A-F asserting UI + DB; edge cases stay in lower layers; CI-only execution.
Rationale: high value, contained cost, honest local limits.
Consequences: E2E never reported as locally executed.
Risks: UI drift -> stable selectors, traces on failure.
Revisit: add journeys only for newly critical business paths.

## ADR-QA-006 GitHub Actions pipeline with marker-union final gate
Status: Accepted.
Context: P0.2 approved GitHub Actions; solo dev; free-tier minutes.
Options: monolithic job; staged parallel with cost gating; nightly-only heavy tests.
Decision: staged pipeline, cheap gates first, expensive tail gated on prerequisites, final gate
asserting mandatory markers executed with no unexpected skip/xfail.
Rationale: fast feedback without weakening release requirements.
Consequences: PR may skip E2E; main/release cannot.
Risks: silent skips -> explicit union assertion.
Revisit: minute budget pressure or self-hosted runner availability.

## ADR-QA-007 Performance testing as trend with critical-path threshold
Status: Proposed (targets unvalidated [A]).
Context: provisional NFR targets; no budget for load infrastructure.
Options: blocking perf on every PR; none; scheduled trend + release threshold.
Decision: scheduled/on-demand perf; non-blocking trend; critical-path regression blocks release.
Rationale: avoids noise-driven failures while protecting posting/availability latency.
Consequences: targets must be validated on the chosen host (ADR-013 pending).
Risks: unrealistic targets -> recalibrate after first real measurements.
Revisit: after host profile decision and first load run.

## ADR-QA-008 No self-certification of AI-generated code
Status: Accepted.
Context: solo developer relying on AI implementation.
Options: trust agent report; independent audit.
Decision: mandatory independent audit (human or separate session) verifying by execution and
diff inspection; agent explanation is not evidence.
Rationale: prevents confident-but-wrong financial/inventory code reaching production.
Consequences: extra review step for Critical/High paths.
Risks: reviewer fatigue -> checklist-driven, scoped audits.
Revisit: never weaken; tooling may assist.

## ADR-QA-009 Mutation testing deferred
Status: Deferred.
Context: cost/benefit for a solo developer.
Options: adopt now; defer; targeted later.
Decision: defer; revisit for finance/costing cores if invariant defects escape.
Rationale: runtime cost high; invariant catalogue gives stronger signal per minute today.
Consequences: coverage percentages remain advisory only.
Risks: weak assertions undetected -> independent audit + vector review mitigate.
Revisit: two or more escaped Critical/High defects in the same module.
