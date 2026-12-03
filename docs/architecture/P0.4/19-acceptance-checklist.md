# D19. P0.4 Acceptance Checklist (objective criteria)

| # | Criterion | Verification | Status |
|---|---|---|---|
| 1 | P0.4 spec generated and read by owner | files present under docs/architecture/P0.4 | pending owner |
| 2 | PG major pin confirmed (17) | STATUS + D14 | RESOLVED (P0.F.1) |
| 3 | Test categories mapped to P0.2 paths | D4 reviewed | ready |
| 4 | Marker taxonomy + final union gate defined | D2/D15 | ready |
| 5 | Real-PG mandate and SQLite prohibition restated | D3/D6 | ready |
| 6 | Concurrency scenarios A-G specified with genuine parallelism | D7 | ready |
| 7 | Journal-balance and immutability trigger proofs specified | D6/D8 | ready |
| 8 | ERP invariant catalogue covers all seven domains | D8 | ready |
| 9 | Six E2E journeys defined with DB assertions | D9 | ready |
| 10 | Golden-vector provenance schema defined | D10 | ready |
| 11 | Security checks + stated limits defined | D11 | ready |
| 12 | Provisional perf targets labelled as assumptions | D12 | ready |
| 13 | Synthetic fictional dataset defined; no real data | D13 | ready |
| 14 | CI stages, triggers, secrets isolation defined (no YAML) | D14 | ready |
| 15 | Blocking gate matrix + flaky policy defined | D15 | ready |
| 16 | AI contract + handoff report + independent audit defined | D16 | ready |
| 17 | Severity/coverage/regression/maintenance policies defined | D17 | ready |
| 18 | Local-vs-CI honesty rule (Termux limits) explicit | D3/D15 | ready |
| 19 | No unverified business policy asserted as truth | D8/D10 | ready |
| 20 | Phase 0 completion report produced | D20 | ready |

P0.4 is complete when rows 1-2 are confirmed by the owner; rows 3-20 are satisfied by this set.
Implementation planning may then begin. Implementation acceptance still requires the ADR-009
concurrency proof suite and ADR-008 trigger proofs to actually pass.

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
