# Project Status

Current phase: **P1R-2 closure applied via apply_p1r2.sh. Acceptance gated on
executed CI evidence + owner actions below.**

Current scope: closure. **No P2 business-module work.** ADR-025 blocks
branch-sensitive modules until branch-level authorization exists.

## Migration chain
Single linear history, head **0024** (installation_state singleton).
Fresh-database upgrade, downgrade-base, re-upgrade, mid-revision (0010)
upgrade, AND a populated-legacy upgrade test (0010 + representative data)
are wired in CI. The populated path is a mandatory marker (legacy_upgrade).

## P1R-2 changes (authored by agent; execution evidence = owner CI)
- P1: role creation requires ROLE_PERMISSIONS_ASSIGN for initial permissions;
  every IAM mutation command enforces its own capability (AC-02).
- P2: platform continuity invariant + advisory serialization (ADR-027);
  self-revocation refused; last-admin protected; denials audited.
- P3: one-time installation (PK-guarded singleton + advisory lock), atomic
  bootstrap, complete-catalogue validation, installation audit event,
  break-glass extension flag.
- P4: complete RFC 5646 grammar (extlang, grandfathered, duplicate rejection);
  registry validity explicitly NOT claimed; en-USA contract correction.
- P5: centralized inactive-org write policy with explicit exemptions (ADR-028).
- P6: populated legacy-upgrade test + mandatory CI marker.
- P7: precise IntegrityError translation in roles/grants/users/provisioning.
- 8.1: CI hard-fails without requirements.lock (owner must generate, Py3.12).
- 8.2: actions pinned to GitHub-API-verified commit SHAs (2026-12-10).
- 8.3: ADR-016 Accepted with minimum operational requirements.
- 8.4: /config/keys now requires authentication.
- 8.5: membership revocation idempotent (ADR-021 refinement).
- 8.7: unsalted identity_digest retained as ACCEPTED RISK (correlation
  purpose; audit reads already platform-gated; HMAC + key rotation is a
  Phase-2 prerequisite; historical rows keep v0 semantics).

**Verification honesty.** The authoring agent has no shell, no PostgreSQL and
no Git access; it executed nothing. Prior batches remain owner-reported CI
green. P1R-2 is APPLIED, NOT VERIFIED, until the owner runs the full pipeline
on Python 3.12 AND 3.14 against PostgreSQL 17 and records the run ids here.

## Open blockers before P2
- ADR-025: branch-level authorization NOT implemented.
- requirements.lock absent (ENV-04) — CI now hard-fails until generated.
- P1R-2 executed CI evidence not yet captured.
- Owner ratification: ADR-027 stricter self-revocation ban + break-glass flag;
  ADR-028 policy matrix; /config/keys auth change; digest accepted risk.

## Environment
Termux, Python 3.14.10. PostgreSQL absent locally; CI is authoritative.
Run mypy as `python -m mypy` from inside `backend/` with no path argument.

Next task: owner — generate requirements.lock under Python 3.12, push, run
full CI, record evidence, ratify the four decisions above.

## Local evidence (owner-executed, Termux Python 3.14.10)
- P1R-2 applier + lint follow-up: py_compile OK; ruff format/check clean on
  src+tests; **212 unit+architecture tests PASSED (observed output)**.
- mypy: only the 4 documented argon2-absence errors; zero new errors.
- Integration, db, concurrency, legacy_upgrade, and full CI remain PENDING
  owner execution. No DB-suite claim is made from this device.
