# D12. Performance Testing

## Provisional targets [A] (small mill; validate on target host class)
| Operation | Target | Notes |
|---|---|---|
| operational read (stock list, ticket lookup) | p95 < 400 ms | 20 concurrent users |
| stock availability check | p95 < 200 ms | indexed balance key read |
| stock movement insert (posting) | p95 < 800 ms | full cross-module txn |
| journal posting | p95 < 800 ms | incl. deferred trigger |
| production completion | p95 < 1200 ms | multi-output + costing + genealogy |
| weighbridge record retrieval | p95 < 300 ms | paginated |
| trial balance / period report | < 10 s | materialized view path |
| concurrent users | 20 nominal, 40 burst | no error-rate rise |
| error rate under load | < 0.1% 5xx | excludes domain 409s |

These are assumptions to be validated, not guarantees. Never described as "fast".

## Representative dataset and workload
Synthetic mill (D13): 2 branches, 4 warehouses, ~50 parties, ~30 variants, 12 months of history:
~200k stock movements, ~50k journal lines, ~20k weighbridge tickets, ~2k production stage runs,
~10k audit rows [A - scale to NFR 1M movements/year projection]. Workload mix: 60% reads,
25% operational postings, 10% reports, 5% reservations, with deliberate hot-key contention on a
shared paddy balance.

## Measurement
Response time percentiles (p50/p95/p99), throughput (req/s), DB time via pg_stat_statements, slow
query log (>500 ms), EXPLAIN (ANALYZE, BUFFERS) for critical queries, connection-pool saturation and
wait time, process RSS memory, deadlock/serialization-failure counts under contention.

## Execution policy
Perf suite is marker perf, scheduled (nightly/weekly on CI) and on-demand before releases; it is
TREND-reporting and non-blocking by default, BUT a regression beyond an agreed threshold on a
critical path (posting, availability) blocks a release candidate until explained. No expensive
load infrastructure: single CI runner + local PG; results archived as artifacts for comparison.
Optimization requires a measured plan; no premature index/partition additions (P0.3 D13).
