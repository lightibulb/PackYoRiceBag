# D18. Unresolved Issues and Risk Register

Inherited P0.1 risks remain canonical (R-01..R-22). P0.3 adds DB-specific risks.

| ID | Risk / unknown | Type | Impact | Validation path | Gate for |
|---|---|---|---|---|---|
| DB-R-01 | PG major pin (17 confirmed) | RESOLVED | dev/prod drift | confirm host; record in STATUS | P0.4 |
| DB-R-02 | ADR-009 locking proof (throughput, lock-order sufficiency) | [T] | race/latency | concurrency proof suite on real PG | inventory/finance acceptance |
| DB-R-03 | deferred trigger overhead at journal volume | [T] | posting latency | benchmark 10k-line batch | ADR-008 monitoring |
| DB-R-04 | hot balance-row contention | [T] | latency NFR miss | contention benchmark | ADR-009 acceptance |
| DB-R-05 | AVCO backdating/recalculation policy | [O] accountant | misstated COGS/inventory | accountant memo; adjustment design | costing implementation |
| DB-R-06 | statutory retention periods (Pakistan) | [O] legal | non-compliance | practitioner memo | retention config |
| DB-R-07 | tax invoice numbering continuity rules | [O] legal | non-compliant numbering | practitioner memo | NumberSeries config |
| DB-R-08 | host profile C vs L (internet/power) | [O] site | wrong backup/topology | uptime + power survey | ADR-013/DB-012 |
| DB-R-09 | genealogy cycle-check cost on deep lineage | [T] | completion latency | benchmark recursive DAG check | production acceptance |
| DB-R-10 | composite FK overhead (redundant UNIQUE) | [T] | write cost | benchmark insert paths | performance sign-off |
| DB-R-11 | module role enforcement trade-off | risk | local bypass of boundaries | CI architecture tests; future SET ROLE ADR | ongoing |
| DB-R-12 | non-transactional migration ops interrupted | risk | partial index/state | documented cleanup; CI migration tests | deploy |
| DB-R-13 | backup cost/automation vs RPO | [A] | RPO miss | cost check; restore drill | DB-012 acceptance |
| DB-R-14 | commingled traceability expectations | [O] field | overstated traceability | site observation | inventory config defaults |
| DB-R-15 | loss bands / moisture evaporation values | [O] field | false abnormal-loss alarms | production trial runs | production config |
| DB-R-16 | rounding commercial values | [O] accountant | settlement disputes | accountant confirmation | money/quantity config |
| DB-R-17 | FX/multi-currency export sales | [O] field | FX design gap | exporter interview | deferred FX engine |

Rule: no [O] item resolved by invention. Coding agents build the configuration seam and STOP short
of choosing a business value. [T] items require reproducible tests before dependent acceptance.
