# Project Status

Current phase: **P2.3 Units of Measurement & Conversions — AUTHORED, execution
evidence pending.** The authoring agent had no shell, no PostgreSQL and no Git
access; it executed nothing itself. On-device gates run via
scripts/apply_p23_uom.sh; CI is authoritative.

Current scope: P2.3 only. No P2.4/P2.5 work has begun.

## Migration chain
Single linear history, head **0027** (mdm units of measurement). CI exercises
fresh upgrade, downgrade-to-base, re-upgrade, mid-revision (0010) upgrade,
AND the populated-legacy upgrade (`legacy_upgrade`).

## Permission registry
66 registered capabilities: 59 organization-scoped, 7 platform-scoped.
Migration 0027 seeds 4 mdm unit codes as frozen literals; grants NOTHING.

## Executed verification evidence
- P2.1 / P2.2 CI: **GREEN, owner-reported 2026-12-11** (run ids not captured
  in the snapshot; record them — P23-09).
- P2.3 CI runs (3.12 and 3.14 / PG17): `PENDING`.
- P2.3 on-device gates: recorded by the apply script output at apply time;
  anything not printed as PASSED there is NOT verified.

## P2.3 delivered (authored)
- UnitOfMeasure / ProductUnit / ProductUnitConversion; org-owned tenancy;
  composite FKs; definition-immutability triggers; canonical protection;
  one-active-base and active-pair partial uniques; dimension-match trigger.
- Deterministic Decimal conversion service (canonical factors, context 28,
  scale-12 HALF_EVEN single quantize, identity exact, explicit
  underflow/overflow, rounding flags). MAUND org-defined ([O] seam).
- 18 endpoints; P1.2 auth at edge AND command; ADR-028 active-org writes;
  P1.4 same-transaction audit (12 actions); read conversions unaudited.

## Open blockers before P2.3 acceptance
- Full CI evidence for head 0027 on 3.12 AND 3.14 / PG17.
- Owner ratification: P23-01 (factor precision), P23-02 (maund seam),
  P23-05 (litre canonical).
- Existing deployments: provisioning + bootstrap + provision-standard call
  (P23-08).

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless installed; CI is
authoritative. Run mypy as `python -m mypy` from inside `backend/`.

Next task: owner — run scripts/apply_p23_uom.sh, push, record CI run ids here
(and the P2.1/P2.2 ids), ratify P23-xx, then begin P2.4 only.

## P2.3 local gate run (operator, 2026-12-11)
Fast subset: **368 passed, 3 failed** — maund prose guard (P23-10), wrong 2.5
maund expectation (P23-11), overflow quantize ordering (P23-12). Fixed, plus
re-audit findings P23-13/14. Re-run result: PENDING. PostgreSQL integration,
concurrency and the full CI matrix remain NOT RUN for head 0027.

## P2.3 math gate run (operator, 2026-12-11)
Focused math file reported **13 passed, 1 failed**
(test_rounding_across_envelope_boundary_overflows). Diagnosed as a WRONG TEST
EXPECTATION (P23-16), not an engine defect: a 12-decimal value does not round at
scale 12. Fixed and strengthened with two genuine envelope-crossing cases.
Re-run result: PENDING (record it here). PostgreSQL integration, concurrency,
legacy_upgrade and the full CI matrix remain NOT RUN for head 0027.
