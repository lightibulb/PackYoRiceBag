# ADR-016: Platform Observability and Web Kernel

Status: Proposed (owner acceptance required; NOT self-accepted, per P0.2 D13 rule 3)
Date: 2026-12-03
Supersedes: nothing. Extends the P0.2 D7 platform allowlist.

## Context
P0.2 D7 states the platform kernel allowlist is exhaustive and that anything else needs an ADR.
That allowlist contains no logging facility, no correlation-id middleware, no HTTP error
handlers, and no health endpoints. P1.1 requires all four, and P0.1 D13 requires /healthz
and /readyz. This is a real gap in the approved specification, not a licence to invent architecture.

## Proposed decision
Add the following to the platform kernel. All are generic and carry no business semantics.

| Item | Location | Kind |
|---|---|---|
| Structured JSON logging, correlation context, redaction | platform/log.py | runtime |
| Correlation-id and access-log ASGI middleware | platform/web/middleware.py | runtime |
| Centralized RFC 9457 exception handlers | platform/web/errors.py | runtime |
| Liveness and readiness endpoints | platform/web/health.py | runtime |

Application configuration remains at pyrb/config.py (already present in the P0.F F-01 tree).
platform/errors.py remains the pure error taxonomy; platform/web/errors.py is only its HTTP binding.

## Rationale
These are cross-cutting transport and diagnostics concerns with exactly one correct implementation
for the whole application. Placing them in a business module would force every module to import
that module, violating P0.2 D6. Duplicating them per module would violate the single-implementation
rule. The platform kernel is the only location consistent with the existing decisions.

## Consequences
- On acceptance, the P0.2 D7 allowlist table must be amended in the same change.
- platform/web imports FastAPI/Starlette. This does not breach domain purity: P0.2 D6 restricts
  module domain/ layers to pure platform parts only. No module domain layer exists yet.
- platform still imports no business module.
- Operational logs remain distinct from the future business audit trail (P0.2 D10).

## Explicitly excluded from this ADR
platform/audit, platform/outbox, platform/jobs, platform/idempotency, platform/numbering,
platform/settings, and platform/{ids,money,quantity}.py. None are created in P1.1.

## Acceptance condition
Owner accepts or rejects. Until then, this ADR and the code it justifies are reported as a
DECLARED DEVIATION in the P1.1 handoff, not as an approved decision.
