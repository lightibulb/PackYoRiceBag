# Handoff — P2.2 authored; applied via script; CI evidence pending

Phase / branch: P2.2 on `main` (uncommitted working tree until the owner commits).
Baseline commit: `f04c216a4fee9a18fbf07859880eed083b235819` (P1R-2, head 0024).
Migration head now **0026**.

## Stopping point
scripts/apply_p22_products.sh written and (when run) applied: 5 new mdm tables,
migration 0026, 7 permissions, 17 audit actions, 26 endpoints, 10 test files,
additive gate extensions, docs. The authoring agent executed nothing (no shell /
no PostgreSQL / no Git). The script runs on-device gates and prints exactly what
passed and what was NOT RUN.

## Design points that must not regress
- Product identity is NOT operational state (no raw/WIP/finished/reserved/damaged).
- combination_key + uq_product_variant_combination is the variant dedupe mechanism;
  defining attribute values and the key are IMMUTABLE (DB trigger).
- Attribute code/value_type/is_variant_defining immutable; enum options APPEND-ONLY.
- Category cycles/self-parent/depth rejected by trigger; hierarchy mutations take
  an organization-scoped advisory lock BEFORE row locks.
- Variant insert order: flush the variant BEFORE its attribute rows.
- No UoM anywhere (P22-01). A unit test asserts this.

## What works, and how it is known
Only what the apply script printed as PASSED on this device, plus whatever CI
confirms. DB/concurrency/legacy claims require CI run ids recorded in STATUS.

## Next concrete step (single task)
Push the branch; record CI run ids (3.12 + 3.14 / PG17) in STATUS.md for BOTH
P2.1 and P2.2; then ratify P22-01/02/03 and re-run the org-admin bootstrap on any
existing deployment.

## Files mid-edit
None (script is idempotent; re-run with PYRB_P22_FORCE=1 after partial failure).

## Read-first list
1. docs/project/STATUS.md
2. this file
3. backend/src/pyrb/modules/mdm/README.md (P2.2 section)
4. docs/adr/ADR-025 / ADR-026 / ADR-028
5. docs/project/OPEN-ISSUES.md (P21-xx, P22-xx)
