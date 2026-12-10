# Project Status

Current phase: **P1R-2 closure applied. CI evidence PENDING (run ids not supplied).**
Current scope: closure complete. **No P2 business-module work has begun.**
ADR-025 blocks branch-sensitive modules until branch-level authorization exists.

## Migration chain
Single linear history, head **0024** (installation_state singleton). CI exercises
fresh-database upgrade, downgrade-to-base, re-upgrade, mid-revision (0010) upgrade,
AND a populated-legacy upgrade (0010 + representative data -> head) as a mandatory
marker (`legacy_upgrade`).

## Permission registry
47 registered capabilities: 40 organization-scoped, 7 platform-scoped.
Classification is by code prefix, not owning module.

## Executed verification evidence
- Commit SHA: `f04c216a4fee9a18fbf07859880eed083b235819`
- CI run (Python 3.12 / PG17): `PENDING`
- CI run (Python 3.14 / PG17): `PENDING`
- Recorded: 2026-12-10T16:43:40Z
- Local (Termux 3.14.10): py_compile OK; ruff format/check clean on src+tests;
  unit + architecture subset PASSED (observed). mypy shows only the four
  documented argon2-absence errors; zero new type errors.
- DB / concurrency / legacy_upgrade / full matrix: PENDING — supply run ids and re-run this script.

The authoring agent executed nothing itself; every green claim above rests on the
operator's CI runs identified by the run ids. No batch is claimed verified on the
agent's own evidence.

## P1R-2 changes (delivered)
- P1 role creation requires ROLE_PERMISSIONS_ASSIGN for initial permissions; every
  IAM mutation command enforces its own capability (AC-02).
- P2 platform continuity invariant + advisory serialization (ADR-027); self-revocation
  refused; last-admin protected; denials audited. Race test isolated on a fresh DB.
- P3 one-time installation (PK-guarded singleton + advisory lock, migration 0024),
  atomic bootstrap, complete-catalogue validation, installation audit, break-glass flag.
- P4 complete RFC 5646 grammar; registry validity explicitly NOT claimed; en-USA
  reclassified well-formed-unregistered (contract correction).
- P5 centralized inactive-org write policy with explicit exemptions (ADR-028).
- P6 populated legacy-upgrade test + mandatory CI marker.
- P7 precise IntegrityError translation; unexpected failures stay observable.
- 8.1 CI hard-fails without requirements.lock; lock auto-refreshed by the ci lock job.
- 8.2 actions pinned to GitHub-API-verified commit SHAs.
- 8.3 ADR-016 Accepted with minimum operational requirements.
- 8.4 /config/keys requires authentication.
- 8.5 membership revocation idempotent (ADR-021 refinement).
- 8.7 unsalted identity_digest retained as ACCEPTED RISK (HMAC + rotation = Phase-2).

## Owner decisions ratified (2026-12-10T16:43:40Z)
- ADR-027: categorical self-revocation ban + --confirm-platform-admin-extension break-glass.
- ADR-028: inactive-org policy matrix (closeout + revocations exempt).
- /api/v1/config/keys: authenticated (breaking for anonymous consumers; none exist).
- identity_digest: unsalted SHA-256 accepted risk for Phase 1 correlation.

## Open blockers before P2
- ADR-025: branch-level authorization NOT implemented. Branch-sensitive modules blocked.
- requirements.lock / full CI evidence still PENDING.
- Organization reactivation API not exposed (P1R-C5); fiscal-year reopen deferred.

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally; CI is authoritative.
Run mypy as `python -m mypy` from inside `backend/` with no path argument.

Next task: owner — confirm run ids recorded, then begin P2 org-scoped modules (mdm)
only. Branch-sensitive modules remain blocked by ADR-025.
