# D14. Project Continuity Specification

## Minimum authoritative state (no competing sources)
| Document | Answers | Update rule |
|---|---|---|
| docs/project/STATUS.md | where are we, what next | every phase/task state change, same PR |
| docs/architecture/P0.1 | what is architecturally true | frozen; changes via new ADR |
| docs/architecture/P0.2 | where code belongs, standards | revised only by explicit revision note |
| docs/adr (+ founding set) | why decided | append-only; supersede never rewrite |
| docs/project/OPEN-ISSUES.md | what is unresolved (R-xx) | on discovery/validation |
| docs/project/HANDOFF.md | how to resume now | end of every session |
| module READMEs | what module owns/exposes | with facade/ownership changes |

## STATUS.md required schema
    # Project Status
    Current phase:
    Last completed phase:      # + date + verdict link
    Current scope:             # ONE active bounded task
    Approved decisions:        # accepted ADR IDs only
    Proposed/deferred:         # ADR-009, ADR-013, policy values
    Open issues:               # R-xx refs (link, do not copy)
    Known failures:            # exact failing tests / broken flows
    Next task:                 # single concrete action
    Environment:               # Termux/PG/Node versions, branch

## Recovery guarantee
A fresh agent with ZERO conversational memory resumes using ONLY: STATUS -> HANDOFF -> this spec set
-> module READMEs. If any is stale, fixing it is part of the task. Conversational claims are NOT
authority; written documents are.

## Anti-duplication
OPEN-ISSUES references P0.1 R-xx IDs, never restates risk text. HANDOFF is a snapshot OVERWRITTEN each
session (git history preserves prior). STATUS is the only living tracker. Two documents asserting
different current states = a defect to fix immediately.
