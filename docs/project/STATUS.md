# Project Status

Current phase: **P2.2 Products & Product Variants — AUTHORED, execution evidence
pending.** The authoring agent had no shell, no PostgreSQL and no Git access; it
executed nothing itself. On-device gates run via scripts/apply_p22_products.sh;
CI is authoritative.

Current scope: P2.2 only (mdm product catalogue). No P2.3–P2.5 work has begun.
ADR-025 blocks branch-sensitive modules; products are organization-scoped master
data and are not branch-sensitive.

## Migration chain
Single linear history, head **0026** (mdm product catalogue). CI exercises
fresh-database upgrade, downgrade-to-base, re-upgrade, mid-revision (0010)
upgrade, AND the populated-legacy upgrade (`legacy_upgrade` marker).

## Permission registry
62 registered capabilities: 55 organization-scoped, 7 platform-scoped.
Classification is by code prefix, not owning module. Migration 0026 seeds the
7 mdm:product* codes as frozen literals and grants NOTHING to roles; existing
deployments attach them via the org-admin bootstrap (P22-09).

## Executed verification evidence
- Prior baseline commit (owner-reported): `f04c216a4fee9a18fbf07859880eed083b235819`
- P2.1 CI run (Python 3.12 / PG17): `PENDING` (inherited, still open)
- P2.1 CI run (Python 3.14 / PG17): `PENDING`
- P2.2 CI runs (3.12 and 3.14 / PG17): `PENDING`
- P2.1 local gate run (operator, 2026-12-11): fast subset **268 passed, 1 failed**;
  diagnosed as a TEST EXTRACTOR defect (P21-12), fixed; re-run result PENDING.
- P2.2 on-device gates: recorded by scripts/apply_p22_products.sh output at apply
  time; anything not printed as PASSED there is NOT verified.

## P2.2 delivered (authored)
- mdm extended (lean profile): ProductCategory / Product / ProductAttribute /
  ProductVariant / ProductVariantAttribute; organization-owned; composite child
  FKs; scope/type/identity immutability triggers; category cycle+self-parent+depth
  trigger; per-product variant combination uniqueness; append-only enum options;
  typed value CHECK plus definition-type trigger.
- 26 HTTP endpoints under /api/v1/mdm; RFC 9457 codes; P1.2 authorization at edge
  AND command; P1.3 org context; ADR-028 active-org write policy (no mdm
  exemption); P1.4 same-transaction audit, 17 mdm.product* business actions.
- Product identity explicitly separated from process stage, inventory condition,
  ownership, reservation and valuation.
- Units of measurement deliberately NOT implemented (P22-01); P2.3 owns UoM.

## Open blockers before P2.2 acceptance
- Full CI evidence for head 0026 on 3.12 AND 3.14 / PG17, plus the inherited
  P2.1 run ids (P22-08).
- Owner ratification of P22-01/02/03 (unit deferral, advisory lock, code mutability).
- Existing deployments: re-run the org-admin bootstrap after upgrade (P22-09).

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless the operator installed
it; CI is authoritative. Run mypy as `python -m mypy` from inside `backend/`.

Next task: owner — run scripts/apply_p22_products.sh, push, record CI run ids
here, ratify P22-xx, then begin P2.3 (units of measurement) only.

## P2.2 local gate run (operator, 2026-12-11)
Fast subset reported **300 passed, 2 failed, 1 warning**:
test_product_catalogue_frozen.py::test_no_unit_of_measurement_is_introduced (P22-10,
prose scanned instead of DDL) and test_route_authorization.py::
test_every_route_is_guarded_or_explicitly_public (P22-11, guards hidden behind an
Annotated alias). scripts/fix_p22_gates.sh applied both fixes plus the re-audit
findings P22-12/13/14. Re-run result: PENDING (record it here).
PostgreSQL integration, concurrency, legacy_upgrade and the full CI matrix
remain NOT RUN for head 0026.
