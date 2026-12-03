# D19. P0.3 Readiness Checklist (objective gates before P0.4)

| # | Condition | Verification | Status |
|---|---|---|---|
| 1 | P0.3 spec generated and read by owner | files exist under docs/architecture/P0.3 | pending owner |
| 2 | PG major pin confirmed (17 target, 16 fallback) | recorded in STATUS + guides | pending |
| 3 | ADR-009/DB-009 proof suite and contention benchmarks | real-PG concurrent tests + benchmark evidence | blocked |
| 4 | ADR-008/DB-008 trigger proof tests | direct-SQL and real-PG concurrency proof suite | blocked |
| 5 | Schema-per-module + role model accepted | D3/D10 reviewed | ready |
| 6 | Composite FK org isolation accepted | D5/D10 reviewed | ready |
| 7 | UUIDv7 + NumberSeries numbering accepted | D4 reviewed | ready |
| 8 | NUMERIC precision ladder accepted | D4/D8 reviewed | ready |
| 9 | Hybrid inventory ledger + zero-drift recompute accepted | D6 reviewed | ready |
| 10 | Genealogy DAG + policy-aware mass balance accepted | D7 reviewed | ready |
| 11 | Journal deferred trigger + immutability accepted | D8 reviewed | ready |
| 12 | Expand-contract migration rules accepted | D12 reviewed | ready |
| 13 | Backup profile + RPO/RTO provisional targets acknowledged | D15 reviewed | pending host survey |
| 14 | No [O] policy value scheduled for hardcoding | D18 + agent contract | ready |
| 15 | P0.4 scope bounded (owner agreement) | STATUS next task | pending |

P0.4 may begin when rows 1-2 and 15 are confirmed; rows 3-14 satisfied by this spec. ADR-009/DB-009
and ADR-008/DB-008 proof tests remain release gates for inventory/finance implementation acceptance.
