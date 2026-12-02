# Final Owner Confirmations and Implementation Gates

## Resolved by P0.F (owner-directed closure)
F-01 canonical repository tree; F-03 deployment lifecycle; F-02 privilege-test semantics; F-04
documentation authority; F-05 PostgreSQL 17 pin; F-07 credential boundaries; F-08 transactional
numbering; F-06 performance evidence requirements.

## Owner confirmations still required before implementation planning starts
1. Confirm Python import package name `pyrb` (root is pyrb; package name was [A] in P0.2).
2. Select deployment host profile C (cloud VPS) or L (on-prem mini-PC + UPS) — ADR-013 remains Proposed.
3. Approve next-phase scope: continuity docs + ADR register promotion + repository/tooling scaffold
   + CI skeleton with PG 17, NOT business logic.
4. Acknowledge proof gates: ADR-009/DB-009 concurrency suite and ADR-008/DB-008 trigger proofs must
   be executed and pass before inventory/finance implementation acceptance.
5. Schedule policy validation: moisture/katoti/price basis (R-01..R-03), WHT/tax/numbering (R-04/05),
   toll/amanat treatment (R-06), overhead/loss bands/rounding/AVCO backdating (R-08/09/21, DB-R-05),
   retention (R-18).
6. Confirm backup RPO acceptance (phase-1 nightly <=24h [A]) or authorize phase-2 WAL/PITR work.

## Implementation gates (future phases; not satisfied by documentation)
| Gate | Requirement | When |
|---|---|---|
| G-01 | STATUS.md, HANDOFF.md, OPEN-ISSUES.md created and current | first planning/scaffold task |
| G-02 | docs/adr/ living register promoted; founding ADRs indexed | scaffold |
| G-03 | CI skeleton runs with PG 17 service; marker-union gate active | scaffold |
| G-04 | concurrency scenarios A-G pass reproducibly on PG 17 | before inventory/finance acceptance |
| G-05 | journal-balance + immutability trigger proofs pass on PG 17 | before finance acceptance |
| G-06 | migration chain + data-preservation tests pass | before any deploy |
| G-07 | security + negative-authorization + SoD tests pass | before any deploy |
| G-08 | verified backup + restore drill evidence | before production deploy |
| G-09 | dependent policy fixtures validated by dated source | before dependent module acceptance |
| G-10 | independent audit for Critical/High AI-generated changes | before merge/release |

No gate is waived by P0.F. Business-policy validations remain open and must not be invented.
