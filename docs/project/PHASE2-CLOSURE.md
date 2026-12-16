# Phase 2 closure assessment

**Verdict: NOT READY FOR CLOSURE** — pending CI execution on head **0030** and
two operational actions. No known critical/high code defect remains open.

The authoring agent had no shell, PostgreSQL, Git or GitHub access. Every green
claim below is either operator-observed or explicitly unverified.

## Finding-by-finding

| Finding | Severity | Resolution | Evidence | Remaining risk |
|---|---|---|---|---|
| F1 advisory-lock ownership | Critical | Implemented (pinned dedicated connection, checked unlock, invalidate on failure) | `test_import_lock_ownership.py` authored; **never executed** | Pool-turnover proof unproven |
| F2 preview/execution parity | High | Implemented (single `validate_row` calling existing domain validators) | unit suites pass; agreement integration authored | Handler edge cases may remain |
| F3 inactive references | High | Implemented (`active_*` lookups; identity probes stay status-agnostic) | `test_import_reference_and_parity.py` authored | Not executed |
| F4 approval audit | High | Implemented (`mdm.import.approved`, same transaction) | `test_import_approval_audit.py` authored | Not executed |
| F5 payload retention | High | **Mechanism complete**; window is an owner decision | terminal clearing + expiry + abandoned jobs; suites authored | Window unscheduled |
| F6 request-body limit | High | **Partial** — middleware done, ingress NOT deployed | middleware tests authored; `verify_ingress_limit.py` shipped | Production unverified |
| F7 duplicate natural keys | Medium | Implemented | `test_import_duplicate_keys.py` authored | Not executed |
| F8 formula injection | Medium | Implemented (NFKC + full whitespace) | unit tests **pass** | Not universal across apps |
| F9 ImportRow transitions | Medium | Implemented (migration **0030**) | shape checker passes; direct-SQL suite authored | Migration never applied here |
| F10 storage effective usability | Medium | Implemented (Option B, additive) | `test_location_effective_status.py` authored | Not executed |
| F11 docs/CI sync | Medium | Partial | STATUS records run 49478706733 / f2193088 | 0030 run id absent |

## Observed evidence

- Operator CI run **49478706733** on commit **f2193088ada6fb13a8bdb404f8bfdced57ffbfb7**: GREEN (owner-reported).
- Local, repeatedly observed: ruff clean, mypy argon2-cascade only, bandit clean,
  **477 unit + architecture passed**, migration 0030 shape OK.
- **Never executed anywhere:** every db-marked suite added during this remediation.

## Path to closure

1. Push head 0030; record the CI run id and confirm the integration stage ran the
   new suites (lock ownership, retention, expiry, effective status, row transitions,
   approval audit, reference policy, duplicate keys).
2. Ratify `docs/project/PHASE2-DECISIONS.md`.
3. Set the retention window; schedule the purge CLI.
4. Deploy the ingress limit; `scripts/verify_ingress_limit.py` must PASS.

Then the verdict becomes **CONDITIONALLY READY**, and **READY** once the recorded
deferrals are ratified.

## Phase 3 entry gate

ADR-025 branch-level authorization is **not implemented**. Organization-level
authorization must not be presented as branch-level security. Resolve it before
procurement, inventory, production, sales or finance become operational.
