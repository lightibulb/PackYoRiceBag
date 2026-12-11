# Project Status

Current phase: **P2.1 Parties & Business Relationships — AUTHORED (re-audited
build), execution evidence pending.** The authoring agent had no shell, no
PostgreSQL, and no Git access; it executed nothing itself. On-device gates run
via scripts/apply_p21_parties.sh; CI is authoritative.

Current scope: P2.1 only (mdm parties). No P2.2–P2.5 work has begun.
ADR-025 blocks branch-sensitive modules until branch-level authorization exists;
parties are organization-scoped master data and are not branch-sensitive.

## Migration chain
Single linear history, head **0025** (mdm party master data). CI exercises
fresh-database upgrade, downgrade-to-base, re-upgrade, mid-revision (0010)
upgrade, AND the populated-legacy upgrade (`legacy_upgrade` marker).

## Permission registry
55 registered capabilities: 48 organization-scoped, 7 platform-scoped.
Classification is by code prefix, not owning module. Migration 0025 seeds the
8 mdm:* codes as frozen literals and grants NOTHING to roles; existing
deployments attach them via the org-admin bootstrap (P21-07).

## Executed verification evidence
- Prior baseline commit (owner-reported): `f04c216a4fee9a18fbf07859880eed083b235819`
- CI run (Python 3.12 / PG17): `PENDING` (inherited P1R-2 gate, still open)
- CI run (Python 3.14 / PG17): `PENDING`
- P2.1 on-device gates: recorded by scripts/apply_p21_parties.sh output at apply
  time; anything not printed as PASSED there is NOT verified.
- DB / concurrency / legacy_upgrade / full matrix for 0025: PENDING CI.

## P2.1 delivered (authored)
- mdm module (lean profile): Party / PartyRole / PartyContact / PartyAddress;
  organization-owned; composite child FKs; scope/type/role-code immutability
  triggers; one-primary-active partial unique indexes with demote->FLUSH->
  promote ordering under the party row lock (F1 re-audit fix).
- 18 HTTP endpoints under /api/v1/mdm; RFC 9457 codes; P1.2 authorization at
  edge AND command; P1.3 org context; ADR-028 active-org write policy (no mdm
  exemption); P1.4 same-transaction audit, 14 mdm.* business actions, PII
  minimized (field names + ids only); phone added to redaction substrings.
- Tests: unit (rules, catalogues, migration-name drift gate), integration
  (lifecycle, roles, contacts, addresses, tenant isolation, API, audit
  atomicity, inactive org), concurrency (role assign, primary races,
  deactivation, disjoint updates). Additive architecture-gate extensions.

## Open blockers before P2.1 acceptance
- Full CI evidence for head 0025 on 3.12 AND 3.14 / PG17 (inherited P1R-2 CI
  run ids also still PENDING).
- Owner ratification of P21-02/03/05/06 design decisions (OPEN-ISSUES).
- Existing deployments: re-run provision_ci_roles.py (mdm grants) and the
  org-admin bootstrap (capability attach) after upgrade (P21-07).
- Doc drift: requirements.lock EXISTS in-tree; stale ENV-04/P1R-J1 "absent"
  text needs reconciliation (P21-08).

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally unless the operator installed
it; CI is authoritative. Run mypy as `python -m mypy` from inside `backend/`.

Next task: owner — run scripts/apply_p21_parties.sh, push, record CI run ids
here, ratify P21-xx, then begin P2.2 (products) only.

## P2.1 local gate run (operator, 2026-12-11)
Operator ran the P2.1 apply script on Termux: fast subset reported
**268 passed, 1 failed** — tests/unit/mdm/test_party_migration_names.py::
test_index_names_match_both_directions. Diagnosed as a TEST EXTRACTOR defect
(P21-12), not ORM/migration drift; the constraint-name test passed and the 13
"ORM-only" names are exactly the indexes migration 0025 creates.
scripts/fix_p21_index_gate.sh applied the fix plus P21-13 test-quality corrections.
Re-run result: PENDING (record it here). PostgreSQL integration, concurrency,
legacy_upgrade and the full CI matrix remain NOT RUN.
