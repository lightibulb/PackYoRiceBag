# D15. Repository Readiness Checklist (objective gates before P0.3)

| # | Condition | Verification | Status |
|---|---|---|---|
| 1 | P0.2 spec generated and read by owner | files exist under docs/architecture/P0.2 | pending owner |
| 2 | Package/import name pyrb confirmed | owner confirmation [A] | pending |
| 3 | PG major pin chosen (16 vs 17) matching host | recorded in STATUS + guides | pending |
| 4 | ADR register promotion plan agreed | D11 accepted | ready |
| 5 | Module profiles + aggregate-pattern root list accepted | D4 reviewed | ready |
| 6 | Dependency matrix + facade-only rule accepted | D6 reviewed | ready |
| 7 | Platform allowlist accepted (no business semantics) | D7 reviewed | ready |
| 8 | Naming/precision/error conventions accepted | D8/D9/D10 reviewed | ready |
| 9 | Quality gates achievable Termux local + CI full | D12 reviewed | ready |
| 10 | Continuity docs created FIRST in P0.3 | D14 | ready |
| 11 | import-linter contracts + architecture tests specified | D6/D12 | ready |
| 12 | Concurrency proof suite location + scenarios fixed | D12; ADR-009 gate | ready |
| 13 | Deployment overrides marked PROVISIONAL | infra/compose design | ready |
| 14 | No [O] policy value scheduled for hardcoding | D9 + agent rule 7 | ready |
| 15 | P0.3 scope bounded to scaffolding/tooling/CI/continuity, NOT business logic | owner agreement | pending |

P0.3 may begin when rows 1-3 and 15 are confirmed; rows 4-14 satisfied by this spec.
