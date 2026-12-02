# ADR-002 — Backend: Python + FastAPI

**Status:** Proposed
**Date:** P0.1 (revised for Python pivot)
**Deciders:** Architect

## Context

Solo developer with AI-assisted implementation. Need: strict typing, native
decimal arithmetic, mature ORM, migration tooling, PDF generation, and a
low learning curve. Financial and inventory workflows are transaction-
and arithmetic-heavy.

## Options considered

Python + FastAPI; Python + Django + DRF; Python + Litestar;
TypeScript + Fastify; TypeScript + NestJS; Go + Chi; Java + Spring Boot;
.NET 8.

## Decision

**Python 3.12+ + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (sync) + Alembic**,
with `uv` for dependency management and `ruff` for linting/formatting.

Routes are sync (`def`, not `async def`) — FastAPI runs them in a thread
pool. SQLAlchemy sessions are sync. Only the worker process is async
(required by `procrastinate`), and it is isolated from the API.

## Rationale

- `decimal.Decimal` is a Python standard-library type. No third-party
  decimal library to trust for money arithmetic. This is the single
  biggest win over TypeScript.
- SQLAlchemy 2.0 typed declarative models provide compile-time-checked
  DB access; mypy catches `Mapped[]` errors that a Drizzle schema would
  catch in TS.
- FastAPI + Pydantic v2 produces OpenAPI 3.1 for free; the frontend
  generates its TypeScript types from that spec. No hand-written
  contract drift.
- Sync SQLAlchemy has no greenlet issues, no session context pitfalls,
  no async-to-sync surprises. Transaction boundaries are trivially
  visible: `with session.begin():`.
- Sync routes in FastAPI are run in a thread pool (default 40 threads).
  At 30 concurrent users this is well inside limits.
- Django rejected: ORM + migrations less flexible for the hand-edited
  triggers P0.1 D9 requires; admin panel is not worth the coupling.
- TypeScript rejected on the pivot because decimal handling is
  materially more error-prone and the ERP domain is decimal-dominated.

## Consequences

- Positive: native Decimal; mature testing stack (pytest + hypothesis +
  testcontainers-python); excellent PDF (`weasyprint`, `reportlab`) and
  email (`aiosmtplib`) libraries; low mental overhead for a solo dev.
- Negative: Python is slower than Node for CPU-bound work — irrelevant
  at this scale (heaviest CPU task is PDF generation, offloaded to
  worker); GIL means true parallelism needs processes — we do not need
  it.
- Neutral: one language backend, one language frontend. No shared
  types at compile time; sharing happens via OpenAPI-generated TS types.

## Risks

- A developer could accidentally use `async def` for a route that calls
  sync SQLAlchemy, blocking the event loop. **Mitigation:** ruff rule
  forbidding `async def` in `apps/api/src/packyoricebag/modules/*/http/`
  except in explicitly-approved files; code review enforces.
- A developer could use `float` for money. **Mitigation:** P0.2 D7
  requires `Money(Decimal, currency)` everywhere; mypy fails on
  `float`-typed money fields; DB columns are `Numeric`, not `Float`.
- `procrastinate` requires an async DB session in the worker, distinct
  from the sync sessions in the API. **Mitigation:** session factories
  are separate; the boundary is the worker process entrypoint.

## Revisit conditions

- If FastAPI's thread-pool concurrency proves insufficient under real
  load (unlikely at 30 concurrent users), move specific routes to
  `async def` with async SQLAlchemy.
- If a critical library forces a framework change, add a sidecar
  process rather than replacing the API framework.
