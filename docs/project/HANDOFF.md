# Handoff — P2.4 authored; applied via script; CI evidence pending

Phase: P2.4 on `main` (uncommitted until the owner commits). Head **0028**.
P2.1–P2.3 CI green is owner-reported (2026-12-11); record run ids (P24-12).

## Stopping point
The P2.4 apply script was written and (when run) applied: org.storage_location,
migration 0028, 5 permissions, 5 audit actions, 9 endpoints, 9 test files,
structural gate extensions, docs. The authoring agent executed nothing.

## Design points that must not regress
- Locations live in `org` (NOT mdm): mdm -> org already exists; the reverse
  would be a cycle. Warehouse columns/commands/DTOs/APIs are UNCHANGED.
- Single-literal SQL in 0028, physical lines <= 100, no noqa inside SQL.
- Inline route guards (P22-11). Every flush/commit INSIDE the IntegrityError
  boundary (P22-12). Keyed reads, never page scans (P22-13).
- FK proofs via INSERT with EXACT constraint names; trigger proofs via UPDATE
  asserting SQLSTATE 23514 + message (P22-15).
- Two composite self-FKs: parent must share organization AND warehouse.
- location_type immutable; leaf types cannot be parents; depth cap 7 ancestors.
- Reparent only childless+active nodes; code never rewritten by a move.
- No quantity/ownership/valuation/capacity columns (P24-03).

## Next concrete step (single task)
Push; record CI run ids (3.12 + 3.14 / PG17) for head 0028 in STATUS.md;
ratify P24-01/03/04/05/06/07; on existing deployments run provisioning +
org-admin bootstrap.

## Read-first list
1. docs/project/STATUS.md
2. this file
3. backend/src/pyrb/modules/org/README.md (P2.4 section)
4. docs/project/OPEN-ISSUES.md (P24-xx)
