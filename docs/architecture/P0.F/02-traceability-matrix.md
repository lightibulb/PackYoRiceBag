# Cross-Document Traceability Matrix

| Finding | P0.1 refs | P0.2 refs | P0.3 refs | P0.4 refs | P0.F resolution | Status |
|---|---|---|---|---|---|---|
| F-01 tree | D4/D5 modules | D2 tree, D3 guide, D4 profiles, D11 docs | D3 schemas | D4 test org | 01 F-01 canonical tree; no duplicate inventory; no docs/modules; e2e via frontend deps | RESOLVED |
| F-03 deployment | D13 deployment/ops | D2 infra, D13 git/release | D12 migrations, D15 backup | D14 CI, D15 gates | 01 F-03 end-to-end lifecycle; rollback/restore rules | RESOLVED (host profile open) |
| F-02 privileges | D5/D16 boundaries | D6/D12 privilege tests | D3 roles, ADR-DB-014 | D6/D14/D15 | 01 F-02 grant-structure vs runtime enforcement | RESOLVED |
| F-04 authority | index/ADR register | D11/D14 continuity | index | D20 Phase 0 report | 01 F-04 authority hierarchy; STATUS single state | RESOLVED |
| F-05 PG major | ADR-004, D2 | D15 checklist | D2, DB-001, D18 | D1/D14 | 01 F-05 pin PG 17; DB-001 Accepted via closure | RESOLVED |
| F-07 credentials | D11 security | D13 git/AI | D15 backup | D11/D14 | 01 F-07 boundary table; CI never holds prod creds | RESOLVED |
| F-08 numbering | D9/D10 numbering | D8 naming | D4, ADR-DB-003 | D6/D8 | 01 F-08 same-txn allocation; advisory lock; no sequences | RESOLVED |
| F-06 perf evidence | D12 NFR | D12 gates | D13 indexing | D12/D15, ADR-QA-007 | 01 F-06 evidence checklist; targets remain [A] | RESOLVED (no claim) |

## Accepted ADR preservation check
All Accepted ADRs from P0.1 (001-008, 010-012, 014-015), P0.3 DB-002..008, DB-010, DB-011, DB-014,
and P0.4 QA-001..006, QA-008 remain unchanged. DB-001 moves from Proposed to Accepted strictly
because the PG major pin is now confirmed within the already-approved ADR-004 range. ADR-009,
ADR-013, DB-009, DB-012, DB-013 and QA-007 remain Proposed/Deferred as before. No business-policy
value (moisture, katoti, price basis, tax, loss bands, rounding, AVCO backdating, retention) is
validated by P0.F.
