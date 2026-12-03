# PackYoRiceBag P0.2 - Repository Structure and Development Standards

Phase: P0.2 (specification only; no scaffolding, no implementation).
Issued: 2026-12-03. Root: pyrb. Python import package: pyrb [A - confirm at P0.3].
Authority chain: P0.1 architecture -> P0.2 repository and standards -> later phases.

Evidence tags: [V] verified / prior decision; [R] recommendation derived from P0.1;
[A] provisional assumption; [O] open, inherited from P0.1 risk register R-01..R-22.

| File | Deliverable |
|---|---|
| 01-p01-decision-extraction.md | D1 inherited decisions + refinements |
| 02-repository-tree.md | D2 complete repository tree |
| 03-directory-guide.md | D3 directory responsibility guide |
| 04-backend-structure.md | D4 backend module structure |
| 05-frontend-structure.md | D5 frontend structure |
| 06-dependency-matrix.md | D6 dependency matrix + communication |
| 07-shared-code-policy.md | D7 shared code policy |
| 08-naming-coding-standards.md | D8 naming + coding standards |
| 09-domain-logic-placement.md | D9 calculation ownership + precision |
| 10-errors-observability.md | D10 errors, logging, audit separation |
| 11-documentation-structure.md | D11 documentation structure |
| 12-testing-quality-gates.md | D12 testing + quality gates |
| 13-git-ai-workflow.md | D13 git + AI-agent workflow |
| 14-project-continuity.md | D14 project continuity |
| 15-readiness-checklist.md | D15 readiness checklist |
| 16-final-verdict.md | final recommendation, self-audit, verdict |

This phase fixes layout, boundaries, naming, standards, logic ownership, precision,
errors, testing, gates, git/AI workflow, continuity. It creates NO code, NO migrations,
NO SQL schema, NO components, NO new infrastructure, NO business-policy values.

<!-- P0F1-ADDENDUM-START -->
## P0.F.1 Reconciliation Addendum
Reconciled by docs/architecture/P0.F1/. T-02 journal status-transition enforcement
+ empty-journal rejection + direct-SQL bypass + 12-scenario matrix (specified, not
executed). T-01 UUIDv7 via uuid6 (ADR-P0F1-001 Proposed). F-05 PG17 authoritative
(DB-001 Accepted). T-04 docs/adr/ planned not actual. T-05 tree labeled TARGET.
T-03 NumberSeries disambiguated. T-06 pg_stat_statements two-step provisioning.
Accepted ADRs preserved; ADR-009/013, DB-009/012/013, QA-007 remain Proposed/Deferred.
No business-policy value validated. No implementation claimed.
<!-- P0F1-ADDENDUM-END -->

<!-- P0F2-ADDENDUM-START -->
## P0.F.2 Technical Closure Verification Addendum
Journal enforcement superseded by P0.F.2/01 (INSERT-posted, entry DELETE, TRUNCATE,
entry_id moves, reversed immutability, closed-period historical, partial unique
source index, ENABLE ALWAYS, entry-row lock, 26-scenario matrix; tests NOT executed).
PostgreSQL 17 mandatory throughout P0.3/P0.4; DB-001 Accepted. UUIDv7 ADR-P0F1-001
remains PROPOSED pending dependency verification. pg_stat_statements privileges and
configuration corrected (superuser install; pg_read_all_stats; restart for max).
Actual repository inventory generated; committed execution logs removed; manifests
rebuilt. Phase 0 NOT FROZEN. See P0.F.2/07-verification-report.md.
<!-- P0F2-ADDENDUM-END -->
