# Handoff — P2.5 authored; CI evidence pending; Phase 2 NOT yet closed

Phase: P2.5 on `main` (uncommitted until the owner commits). Head **0029**.
P2.1-P2.4 CI green is owner-reported; record run ids (P25-12).

## Stopping point
The P2.5 apply script was written and (when run) applied: 2 new mdm tables,
migration 0029, 6 permissions, 6 audit actions, 11 endpoints, 7 test files,
structural gate extensions, docs. The authoring agent executed nothing.

## Design points that must not regress
- Every import write delegates to an EXISTING command handler. No second
  validation or persistence path.
- Preview is a DB precondition of approval/execution (CHECK on previewed_at).
- References resolve by CODE within the org; never by client UUID.
- Protected headers rejected; job status never client-supplied.
- Session-scoped advisory lock for execution (per-row commits release xact locks).
- party and product handlers return TUPLES; others return the record.
- Export neutralizes formulas in the CSV only; stored values untouched.
- Single-literal SQL, lines <=100, inline route guards, UUIDv7 random-tail codes.

## Next concrete step (single task)
Push; record CI run ids (3.12 + 3.14 / PG17) for head 0029 in STATUS.md; ratify
P25-01/02/03/04; then assess Phase 2 closure across P2.1-P2.5.

## Read-first list
1. docs/project/STATUS.md
2. this file
3. backend/src/pyrb/modules/mdm/README.md (P2.5 section)
4. docs/project/OPEN-ISSUES.md (P25-xx)
