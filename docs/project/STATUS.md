# Project Status

Current phase: **P2.4 Warehouses, Storage Locations & Operational Structure —
AUTHORED, execution evidence pending.** The authoring agent had no shell, no
PostgreSQL and no Git access; it executed nothing itself. On-device gates run
via the P2.4 apply script; CI is authoritative.

Current scope: P2.4 only. No P2.5 work has begun.

## Migration chain
Single linear history, head **0028** (org storage locations). CI exercises
fresh upgrade, downgrade-to-base, re-upgrade, mid-revision (0010) upgrade,
AND the populated-legacy upgrade (`legacy_upgrade`).

## Permission registry
71 registered capabilities: 64 organization-scoped, 7 platform-scoped.
Migration 0028 seeds 5 org:locations.* codes as frozen literals; grants NOTHING.

## Executed verification evidence
- P2.1 / P2.2 / P2.3 CI: **GREEN, owner-reported 2026-12-11** (run ids not
  captured in the snapshot; record them — P24-12).
- P2.4 CI runs (3.12 and 3.14 / PG17): `PENDING`.
- P2.4 on-device gates: recorded by the apply script output at apply time;
  anything not printed as PASSED there is NOT verified.

## P2.4 delivered (authored)
- org.storage_location extends the accepted P1.3 chain. Warehouse columns,
  commands, DTOs and APIs UNCHANGED; only uq_warehouse_org_id added as a
  composite-FK target. No duplicate warehouse abstraction or API.
- Adjacency-list hierarchy; two composite self-FKs (org + warehouse);
  scope/type immutability, cycle, depth (8 levels), leaf-parent, active-parent
  and active-warehouse trigger; org-scoped advisory lock for mutations.
- Controlled immutable types / mutable purposes; optional floor_level; code
  unique per warehouse forever; childless-only reparenting; strict location
  deactivation; non-cascading effective-usability rule.
- 9 endpoints; P1.2 auth at edge AND command; ADR-028 active-org writes;
  P1.4 same-transaction audit (5 actions); reads unaudited.
- Capacity and warehouse type deliberately DEFERRED (P24-03/04) to avoid an
  org -> mdm module cycle and speculative schema.

## Open blockers before P2.4 acceptance
- Full CI evidence for head 0028 on 3.12 AND 3.14 / PG17.
- Owner ratification: P24-01 (module placement), P24-03 (capacity deferral),
  P24-04 (warehouse type deferral), P24-05/06/07 (reparent, asymmetry, leaf rule).
- Existing deployments: provisioning + bootstrap (P24-11).

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless installed; CI is
authoritative. argon2 absence locally produces a documented 4-error mypy
cascade in iam/application/auth_service.py. Run mypy from inside `backend/`.

Next task: owner — run the P2.4 apply script, push, record CI run ids here
(and the P2.1–P2.3 ids), ratify P24-xx, then begin P2.5 only.

## P2.4 integration run (operator, 2026-12-11)
Reported **258 passed, 10 failed** — all failures were fixture code collisions
(P24-13), not schema or command defects. Fixed, plus the depth-cap test premise
(P24-14). Re-run result: PENDING (record it here). Concurrency and the full CI
matrix for head 0028 remain to be confirmed.

## P2.4 integration re-run (operator, 2026-12-11)
After the fixture-code fix: **267 passed, 2 failed** — both wrong TEST premises
(P24-15 reparent guard order, P24-16 org-deactivation order), not engine defects.
Fixed. Re-run result: PENDING (record it here). P2.4 concurrency and the full CI
matrix for head 0028 remain to be confirmed.
