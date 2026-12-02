# ADR-006 — API: REST plus JSON with strict conventions

**Status:** Proposed
**Date:** P0.1

## Context
Same-origin SPA is the only client in v1. Possible external integrators (banks, tax, Tally-like tools) later.

## Options considered
REST plus JSON; GraphQL; tRPC; gRPC.

## Decision
REST plus JSON, `/api/v1/`, conventions in D11. OpenAPI auto-generated from Zod. No GraphQL, no tRPC (would couple frontend and backend too tightly and complicate the future external API), no gRPC (irrelevant for a browser SPA).

## Rationale
- REST is trivially consumable by any future client or partner.
- Zod schemas serve both server validation and frontend contract.
- tRPC rejected: convenient but monolithic-client-locked.
- GraphQL rejected: complexity not justified at this scale.

## Consequences
- Positive: universal client support, tooling, cacheability.
- Negative: over-fetching possible; mitigated by sparse fields parameter.
- Neutral: state-changing sub-resource endpoints (`/submit`, `/post`) are explicit REST-adjacent verbs — documented convention.

## Risks
- Ad-hoc endpoint proliferation. Mitigation: naming conventions in D11 plus code review.

## Revisit conditions
- If third-party integrators demand it, add a thin GraphQL layer as an adapter; the domain model remains REST-backed.
