# Handoff — P2.3 authored; applied via script; CI evidence pending

Phase: P2.3 on `main` (uncommitted until the owner commits). Head **0027**.
P2.1/P2.2 CI green is owner-reported (2026-12-11); record run ids (P23-09).

## Stopping point
scripts/apply_p23_uom.sh written and (when run) applied: 3 new mdm tables,
migration 0027, 4 permissions, 12 audit actions, 18 endpoints, 11 test files,
additive gate extensions, docs. The authoring agent executed nothing.

## Design points that must not regress
- Single-literal SQL in 0027 (no implicit concatenation — 0026 lesson).
- Inline route guards (P22-11). Flush INSIDE IntegrityError boundaries
  (P22-12). Single-entity command returns (RC5). FK proofs via INSERT with
  EXACT constraint names; trigger proofs via UPDATE + sqlstate (P22-15).
- Factors NUMERIC(24,12) immutable forever; canonical factor=1, protected.
- MAUND never seeded; org-defined explicit factor ([O] seam, P23-02).
- Conversion: context 28, one quantize scale 12 HALF_EVEN, identity exact,
  underflow/overflow explicit; property tolerances DERIVED, not approx.
- One active base per product; dimension-match trigger; packaging factor
  immutable with active-pair partial unique + deactivation history.

## Next concrete step (single task)
Push; record CI run ids (3.12 + 3.14 / PG17) for head 0027 in STATUS.md;
ratify P23-01/02/05; on existing deployments run provisioning + bootstrap +
POST /units/provision-standard.

## Read-first list
1. docs/project/STATUS.md
2. this file
3. backend/src/pyrb/modules/mdm/README.md (P2.3 section)
4. docs/project/OPEN-ISSUES.md (P23-xx)
