# D15. Risks, Assumptions, and Unresolved Decisions Register

| ID | Item | Type | Impact if wrong | Validation path | Gate for |
|---|---|---|---|---|---|
| R-01 | Moisture deduction practice (thresholds, sliding scales) | [O] field | wrong payable qty/price | interviews with 2–3 mills + written contract samples | procurement implementation |
| R-02 | Katoti: negotiated vs standard; quantity vs value effect | [O] field | settlement disputes | same interviews; model as typed policy | procurement |
| R-03 | Price basis: wet weight / dry-equivalent / contract-specific | [O] field | valuation & AP errors | contract samples; PriceBasisPolicy variants | procurement + costing |
| R-04 | WHT classification & timing on paddy; WHT on advances | [O] legal/accountant | statutory non-compliance | licensed Pakistani tax practitioner; written memo | tax module + payments |
| R-05 | Current Pakistani sales-tax/e-invoicing requirements for rice | [O] legal | non-compliance, numbering rules | practitioner memo; verify sequential invoice numbering rules | invoicing, numbering |
| R-06 | Toll milling & amanat legal/accounting treatment | [O] accountant | misstated assets/liabilities | practitioner + mill practice survey | custody accounting |
| R-07 | Commingling practice per warehouse | [O] field | traceability claims overstated | site observation | inventory config defaults |
| R-08 | Overhead absorption: fixed/variable split, normal capacity | [O] accountant | IAS 2 misstatement | accountant + mill cost data | costing policies |
| R-09 | Normal loss bands per stage (incl. moisture evaporation) | [O] field | false abnormal-loss alarms | production trial runs with measurements | production completion rules |
| R-10 | Export blending & landed-cost capitalization | [O] accountant | export costing errors | exporter interview + accountant | costing extension |
| R-11 | Mill internet uptime / power (load-shedding, UPS) | [O] site | wrong deployment profile; corruption risk | measured uptime log ≥ 2 weeks + power survey | ADR-013 acceptance |
| R-12 | Weighbridge indicator make/protocol (RS-232 etc.) | [O] hardware | integration rework | inspect installed indicator; protocol doc | future integration only |
| R-13 | Hot balance-row contention throughput | [A] technical | latency NFR miss | contention benchmark in proof suite | ADR-009 acceptance |
| R-14 | Deferred trigger overhead at journal volume | [A] technical | posting latency | benchmark 10k-line batch | ADR-008 monitoring |
| R-15 | PG job queue throughput | [A] technical | job backlog | load test at 50 jobs/s | ADR-012 revisit threshold |
| R-16 | Threadpool/pool sizing at 40 burst users | [A] technical | saturation | load test | NFR sign-off |
| R-17 | Urdu/RTL UI demand | [O] field | rework of UI layer | operator interviews | UI phase |
| R-18 | Legal record retention period | [O] legal | audit retention misconfig | practitioner memo | retention config |
| R-19 | Single-developer bus factor + AI code drift | risk | invariant erosion | HARD CI gates (import rules, privilege tests, D10 suite); documentation discipline | every phase |
| R-20 | Termux limits (no Docker, RAM) | [V] constraint | local env drift vs CI | CI is authoritative; native-PG test parity | ongoing |
| R-21 | Rounding/precision conventions (PKR, kg 3dp, rates 6dp) | [A] provisional | settlement rounding disputes | accountant confirmation; configurable | money/quantity VOs |
| R-22 | Multi-currency export sales (USD) | [O] field | FX design gap | exporter interview; columns reserved | deferred FX engine |

Rule: no [O] item may be resolved by invention. Coding agents encountering an [O] must implement
the configuration seam and STOP short of choosing a business value.
