# ADR-005 — DDD bounded contexts as module boundaries

**Status:** Accepted
**Date:** P0.1

## Context
Monolith needs internal structure to avoid becoming a big ball of mud. Domains identified in the research phase are non-overlapping in responsibility once conflicts are resolved (see D5).

## Options considered
- Layered by technical concern (controllers/services/models).
- Feature-folder-by-screen (UI-driven).
- DDD bounded contexts.
- Hexagonal ports-and-adapters across the whole app.

## Decision
DDD bounded contexts as top-level modules, each structured hexagonal internally (domain, application, infrastructure, http). Fourteen contexts listed in D5.

## Rationale
- Maps 1:1 to the operational reality the system models.
- Each context has one clear owner of each entity, resolving ownership conflicts.
- Allows future extraction to services without rewrites.
- Prevents the I-will-just-join-these-two-tables anti-pattern because it crosses a bounded-context line that requires an explicit port.

## Consequences
- Positive: clear ownership, testable boundaries, scalable mental model.
- Negative: more files than a simple MVC app; overkill for trivial CRUD screens.
- Neutral: some modules are thin (Document Mgmt, Notifications) — acceptable.

## Risks
- Over-fragmentation if contexts multiply. Mitigation: contexts cannot be created without an ADR amendment; the fourteen in D5 are the definitive list for v1.

## Revisit conditions
- If a new operational area appears (for example logistics or fleet), add a new context via a new ADR.
