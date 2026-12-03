# D15. Quality Gates

## Blocking matrix
| Check | PR | merge to main | release candidate | production deploy |
|---|---|---|---|---|
| format + lint + eslint | BLOCK | BLOCK | BLOCK | BLOCK |
| mypy + tsc | BLOCK | BLOCK | BLOCK | BLOCK |
| architecture tests (imports, commit ownership, error contract) | BLOCK | BLOCK | BLOCK | BLOCK |
| unit tests (backend + frontend) | BLOCK | BLOCK | BLOCK | BLOCK |
| migration validation (fresh chain + drift) | BLOCK | BLOCK | BLOCK | BLOCK |
| integration + db tests (real PG) | BLOCK | BLOCK | BLOCK | BLOCK |
| concurrency suite (D7) | BLOCK | BLOCK | BLOCK | BLOCK |
| journal-balance + immutability trigger proofs | BLOCK | BLOCK | BLOCK | BLOCK |
| security suite + dependency scans (high/critical) | BLOCK | BLOCK | BLOCK | BLOCK |
| OpenAPI drift | BLOCK | BLOCK | BLOCK | BLOCK |
| DB privilege tests | BLOCK | BLOCK | BLOCK | BLOCK |
| build verification | BLOCK | BLOCK | BLOCK | BLOCK |
| E2E six workflows | optional | BLOCK | BLOCK | BLOCK |
| perf trend | report | report | threshold regression BLOCK | report |
| manual acceptance checklist (D19/release) | n/a | n/a | BLOCK | BLOCK |
| verified backup + restore evidence | n/a | n/a | BLOCK | BLOCK |

## Anti-green-washing rules
- Final gate asserts the union of mandatory markers actually executed; unexpected skip or xfail
  fails the pipeline. Skipped mandatory tests are never silently green.
- xfail requires a linked issue and an expiry review; permanent xfail on an invariant is forbidden.
- Coverage thresholds are advisory signals; they never substitute for invariant tests.
- No gate may be disabled to ship; disabling requires an ADR and owner approval.

## Flaky test policy
A test that fails intermittently is quarantined ONLY by opening a defect marked High, assigning an
owner, and marking it with a tracked issue id; it must be fixed within an agreed window [A: 7 days].
Re-running until green is prohibited as a resolution. Quarantine never applies to concurrency or
financial/inventory invariant tests — those block until genuinely fixed.

## Local vs CI honesty
Local scripts/check.sh runs the fast subset (format, lint, types, architecture, unit, integration if
PG is up). It MUST print which mandatory categories were not run (concurrency, E2E, perf, scans).
CI is authoritative. No agent may report CI-only suites as locally executed.

<!-- P0F2-JOURNAL -->
## P0.F.2 journal-enforcement correction
Authoritative design: docs/architecture/P0.F.2/01-journal-enforcement-v2.md.
Prior line-only / four-trigger descriptions are superseded. Required coverage:
INSERT-as-posted, draft->posted without line mutation, empty journals, line
INSERT/UPDATE/DELETE, entry_id moves, entry DELETE, TRUNCATE, posted-column edits,
reversed immutability, historical closed-period entries, partial unique source
index, ENABLE ALWAYS triggers, entry-row FOR UPDATE lock, deferred COMMIT
validation, and the 26-scenario acceptance matrix. Tests are specified, not executed.
<!-- /P0F2-JOURNAL -->
