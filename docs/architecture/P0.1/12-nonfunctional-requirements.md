# D12. Non-Functional Requirements

All numeric targets are PROVISIONAL [A] unless marked HARD. Validation method listed; targets are
refined after field/load validation, never silently relaxed.

| Area | Requirement | Target | Status | Verification |
|---|---|---|---|---|
| Data integrity | ledger↔balance drift | 0 | HARD | nightly recompute job + CI invariant tests |
| Data integrity | unbalanced posted journal | 0 | HARD | deferred trigger + proof tests |
| Data integrity | silent negative stock | 0 | HARD | concurrency suite scenarios 1–3 |
| Data integrity | duplicate posting | 0 | HARD | scenarios 4–5 |
| Availability | uptime during mill business hours | ≥ 99.0% monthly | [A] | uptime monitor |
| Performance | operational read latency | p95 < 400 ms at 20 concurrent users | [A] | load test on target host class |
| Performance | posting command latency | p95 < 800 ms (receipt/delivery/stage completion) | [A] | load test |
| Performance | weighbridge ticket entry | median ≤ 30 s operator time | [A] | field usability test |
| Scalability | branches / volume | 5 branches, ≥ 1M movements/year without redesign | [A] | index plan; yearly partitioning of movement ledger reserved |
| Concurrency | supported users | 20 nominal, 40 burst | [A] | threadpool/pool sizing test |
| Recoverability | RPO | ≤ 24 h phase 1 (nightly dump); target ≤ 15 min phase 2 (WAL archiving) | [A] | backup logs; restore drill |
| Recoverability | RTO | ≤ 4 h single-host rebuild | [A] | quarterly timed restore drill |
| Security | baseline | OWASP ASVS L2 subset (auth, session, access control, input) | [A] | checklist review per release |
| Security | audit retention | ≥ 7 years | [A — legal retention [O]] | retention job config |
| Observability | request tracing | 100% requests carry correlation id; structured JSON logs | HARD | log audit in CI |
| Observability | error alerting | alert < 5 min from occurrence | [A] | error tracker test alert |
| Maintainability | module fences | 0 cross-schema writes; import rules pass | HARD | import-linter + schema privilege tests in CI |
| Testability | domain coverage | ≥ 90% on domain layer; 100% of D10 scenarios automated | HARD | CI gate |
| Testability | CI duration | full pipeline < 10 min | [A] | pipeline timing |
| Accessibility | core forms | WCAG 2.1 AA subset (labels, contrast, keyboard) | [A] | audit of top 10 screens |
| Usability | language | English initial; i18n-ready; Urdu demand [O] | [A] | field validation |
| Portability | dev environment | full stack runs natively in Termux | HARD | documented setup script run |
