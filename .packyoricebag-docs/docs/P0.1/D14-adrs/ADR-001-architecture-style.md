# ADR-001 — Architecture style: modular monolith

**Status:** Accepted
**Date:** P0.1
**Deciders:** Architect

## Context
Solo developer, AI-assisted implementation, low infra budget, dense transactional domain (accounting plus inventory), heavy intra-document consistency requirements. Options were evaluated in R1.

## Options considered
- Modular monolith (DDD, in-process modules, strong transactional consistency).
- Microservices (per-context services).
- Layered monolith (classic MVC).
- Pure event-driven (Kafka-style, event sourcing everywhere).

## Decision
Modular monolith. Bounded contexts as in-process modules, each with ports-and-adapters at the module edge. Database is a single Postgres. Cross-context communication uses explicit application ports for synchronous paths and a transactional outbox for asynchronous paths.

## Rationale
- Cross-context atomicity (purchase receipt plus stock movement plus journal) is trivial inside one process and DB.
- Operational cost minimal — one deploy unit.
- Solo developer’s cognitive load manageable.
- DDD module discipline recovers 80 percent of microservices modularity benefit without the distributed-systems cost.

## Consequences
- Positive: simple deploys, single transaction span, fast iteration.
- Negative: cannot independently scale modules; a module bug can affect others at runtime.
- Neutral: must actively enforce module boundaries (import linting, code review) — otherwise the monolith erodes.

## Risks
- Module erosion over time. Mitigation: ESLint rule forbidding cross-module deep imports; only `modules/X/index.ts` is importable.

## Revisit conditions
- A specific module’s scaling or availability becomes independently critical (for example weighbridge at 10x current load) — then extract that module to a service.
- Team grows beyond 4 to 5 developers and deployment contention appears.
