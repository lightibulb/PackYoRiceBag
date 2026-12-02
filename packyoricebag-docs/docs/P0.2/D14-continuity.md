# D14 — Project Continuity Specification

The project must be recoverable from cold start by a fresh AI session
that has no conversational memory. Four documents are the authoritative
state. They are the only allowed state documents; adding a fifth
requires an ADR.

## docs/PROJECT_STATUS.md

Single source of truth for phase progress. Structure:

~~~text
# Project Status

**Last-Updated:** YYYY-MM-DD
**Current phase:** <P0.2 | P0.3 | P1 | ...>
**Current sprint scope:** <one sentence>

## Completed phases

- P0.1 — Architecture. Frozen. Location: docs/P0.1/
- P0.2 — Repository standards. Frozen. Location: docs/P0.2/
- ...

## Active scope

- <list of modules/tasks currently being implemented>

## Blocked

- <list of blocked items with blocker description>

## Ready for next

- <list of tasks queued for the next session>

## Recent decisions

- <date> — <brief decision> — ADR link

## Known failures

- <test that currently fails> — why — who owns it — when expected to fix
~~~

Update PROJECT_STATUS.md at the end of every session.

## docs/NEXT_TASK.md

The concrete next action. Structure:

~~~text
# Next Task

**Updated:** YYYY-MM-DD
**Task:** <one sentence>

## Context needed

- Module docs to read: <list>
- ADRs to read: <list>
- Code areas: <list of paths>

## Definition of done

- <checklist items>

## Notes

- <any state left behind by the previous session>
~~~

Update NEXT_TASK.md whenever the active task changes. If a session ends
mid-task, the handoff report from D13 goes here.

## docs/OPEN_ISSUES.md

A list of unresolved decisions and known bugs. Structure:

~~~text
# Open Issues

Each item:
- **ID:** I-NN
- **Opened:** YYYY-MM-DD
- **Category:** business-rule | bug | performance | security | dependency
- **Status:** open | investigating | blocked-on-field-validation
- **Description:** what is unresolved
- **Impact:** which modules are affected
- **Options considered:** if any
- **Recommended next step:** what would resolve it
- **Linked ADR / R-number from P0.1:** if applicable
~~~

The R-01 through R-16 items from P0.1 D15 are seeded into OPEN_ISSUES.md
at P0.3 start.

## docs/DECISIONS_INDEX.md

Pointer file. Lists every ADR (number, title, status, one-line
summary). The ADR files themselves are authoritative; the index only
links.

## The single-source rule

There is exactly one place each fact lives:

- Phase state and completion → `PROJECT_STATUS.md`.
- Current work → `NEXT_TASK.md`.
- Unresolved decisions and bugs → `OPEN_ISSUES.md`.
- Accepted and proposed architecture decisions → `docs/adr/`.
- Module behaviour → `docs/modules/<module>.md`.
- Deployment procedures → `docs/runbooks/`.

No duplication. A session-start protocol is:

1. Open `PROJECT_STATUS.md` (understand where we are).
2. Open `NEXT_TASK.md` (understand what is next).
3. Open `OPEN_ISSUES.md` (understand what is unresolved).
4. Open `DECISIONS_INDEX.md` if a decision seems unclear, then the
   referenced ADR.
5. Open the module doc for the module to be touched.
6. Read the actual code. Do not trust any doc over the code if they
   disagree; if they disagree, stop and report.

## Cold-start checklist for a new session

Before doing any work, verify:

- PROJECT_STATUS.md phase matches the directory that contains the last
  changed files (a mismatch means the last session forgot to update —
  report it, do not silently fix it).
- NEXT_TASK.md names a task the agent can attempt with the listed
  context.
- OPEN_ISSUES.md does not contain a blocker marked `blocking` for this
  task.

If any of these checks fail, the agent writes a `Handoff` note explaining
the mismatch and stops, rather than proceeding on ambiguous state.

## What must never appear in continuity docs

- Chat transcripts.
- Verbatim quotes from prior AI sessions.
- Plans that have not been approved by the human operator.
- Personal notes.
