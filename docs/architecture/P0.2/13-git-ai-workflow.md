# D13. Git Workflow and AI-Agent Contract

## Git (solo practical)
main protected (CI green; no direct app-code commits). Short-lived branches feat/fix/chore/docs/adr
with scope-slug; squash merge. Conventional Commits, scope=module. Tags v0.x.y; release.yml builds
images on tag; deploy over SSH. Migrations expand-contract; NEVER edit merged revision; new revision
to fix. Rollback = revert commit + previous image; schema forward-compatible; destructive change
needs ADR + backup checkpoint. Review = solo self-review + CI as second reviewer; PR uses report
template. Docs-only changes still go through CI.

## AI coding-agent contract (15 binding rules)
1 Read STATUS + P0.2 + relevant P0.1 before modifying code.
2 Inspect existing tree before creating files; follow profiles; no speculative dirs.
3 No architecture redesign without ADR PROPOSAL (never self-accept).
4 Do not modify unrelated modules.
5 Do not duplicate existing functionality (search facades first).
6 Do not silently change public interfaces (facade/__all__, API, error codes).
7 Do not invent business rules; [O] -> build seam, stop short of values.
8 Do not bypass module boundaries (facade-only; owner-only writes).
9 Do not weaken tests to make implementation pass.
10 Do not remove validation to hide failures.
11 No financial/inventory logic change without accompanying tests (real PG where required).
12 Never claim tests passed unless executed; report commands + results.
13 Report ALL changed files.
14 Report assumptions and unresolved issues explicitly.
15 Report failed tests and incomplete work honestly.

## Implementation report template (every task)
    ## Implementation Report - <task>
    Scope requested:
    Files changed (full list):
    Architecture refs used (P0.1 / ADR / P0.2):
    Boundary check (modules touched; facade calls):
    Tests executed (exact commands) + results:
    Tests NOT executed + reason:
    Quality gates run locally + results:
    Assumptions made [A]:
    Unresolved issues [O] (R-xx refs):
    Deviations from spec (zero, or ADR proposal attached):
    Next recommended task:

## Handoff report template (written to docs/project/HANDOFF.md)
    ## Handoff - <date>
    Phase / branch / last commit:
    Task in progress + exact stopping point:
    What works (verified how):
    What is broken / failing tests (exact output):
    Decisions made this session (ADR refs or none):
    Files mid-edit (list):
    Environment notes (Termux/PG/Node state):
    Next concrete step (single task):
    Read-first list for next session:

## Session-start protocol
Read order: STATUS -> HANDOFF -> P0.2 D6/D8/D9 -> relevant P0.1 -> target module README.
Then inspect tree. Then act.
