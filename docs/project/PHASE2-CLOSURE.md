# Phase 2 closure assessment

**Recommendation: PHASE 2 CODE-COMPLETE, OPERATIONAL GATES OPEN.**

This file is the single authoritative closure statement. Earlier appended
verdicts are superseded by this one.

## Verified evidence

- Commit `ee40077e68eda866f188dbc0375e04ed3e0b48d7`
- CI run `49796098049` — conclusion `success`, **FULL** verification
- 898 JUnit testcases; all 16 required suites present; marker-union gate observed
- Migration head **0031**; permission registry **78**

Verification was performed by `scripts/verify_ci_evidence.py`, which matches the
run SHA to the working tree and parses the run's JUnit artifacts. A green job
alone was never accepted as proof.

## Finding disposition

| Finding | State | Basis |
|---|---|---|
| F01 ingress body limit | **VERIFICATION BLOCKED** | Middleware, Caddy template and probe implemented and tested. Production deployment NOT performed. |
| F02 CLI authentication | **FIXED** | CookieJar + redirect refusal; real-app uvicorn flow tested. |
| F03 purge concurrency | **FIXED** | Parent-row lock + eligibility recheck; scenarios A–E exercised. |
| F04 retention authorization | **PARTIALLY FIXED** | Capability, route and handler verified. End-to-end **bootstrap grant path unproven**. |
| F05 preview/execution parity | **FIXED** | Shared validators; parity suites passing. |
| F06 ImportRow invariants | **FIXED with accepted limitation** | 0030/0031 enforce transitions and `entity_id` immutability. Polymorphic existence is application-enforced by design. |
| F07 advisory-lock pool | **FIXED** | Ownership and capacity tested. Cancellation path not separately tested. |
| F08 documentation | **FIXED** | This document is authoritative. |
| F09 retention observability | **FIXED** | Structured counters, exit codes, documented cadence. |

## Gates

- **D10 — abandoned uploads: DEFERRED to Phase 3 at Phase 2 closure.** 90-day
  window approved as policy only; Phase 2 retained `uploaded` and
  `preview_ready` payloads indefinitely. Phase 3 Workstream 2 later implemented
  expiration via migration 0035 (`expired` state); see `PHASE3-GATES.md`.
- **D11 — production ingress: OPEN.** Deployment artifacts are now present
  (Dockerfile, Compose, Caddyfile, worker entry, deployment guide), but this is
  not closed by middleware, CI, or static artifact checks. Requires deploying
  the stack and a passing `verify_ingress_limit.py` probe against the real public
  HTTPS endpoint.
- **D12 — ADR-025 branch authorization: OPEN, HARD PHASE 3 GATE.** Organization
  authorization is not branch authorization. See `PHASE3-GATES.md`.

## What this document does not claim

CI migration tests are not a production migration. Application middleware is not
ingress protection. A permission in the catalogue is not a provisioned grant.
Those distinctions are the reason this recommendation is not "PHASE 2 CLOSED".
