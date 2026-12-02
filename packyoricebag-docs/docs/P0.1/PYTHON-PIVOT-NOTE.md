# Python pivot note (applies to P0.1)

P0.1 was originally authored against a TypeScript + Fastify backend.
The pivot to Python + FastAPI (recorded here as ADR-002 rev and
ADR-011 rev) changes the following P0.1 sections:

- **D1** — the module map table and the stack paragraph: read
  "TypeScript + Fastify" as "Python + FastAPI".
- **D2** — fully rewritten.
- **D9** — the `PostingSpec` shape is unchanged; only the language
  the code is written in changes.
- **D10** — the S5 scenario mentions "pg-boss" — read as
  "procrastinate + outbox drain".
- **D11** — the application-layer pattern uses TS examples; the
  Python layout in P0.2 D4 is authoritative. The API conventions are
  language-neutral and unchanged.
- **D12** — one mention of `@sentry/node` — read as
  `sentry-sdk`.
- **D13** — Docker Compose deployment is language-neutral and
  unchanged. The app container now runs `uvicorn`, worker runs
  `python -m packyoricebag.worker`.
- **D14 ADR-002, ADR-011** — rewritten in place (P0.1 was still
  "Proposed", so no formal supersession ADR is required).

Everything else in P0.1 — inventory architecture, production and
costing architecture, financial architecture, transaction and
concurrency specification, non-functional requirements, deployment —
is language-neutral and remains authoritative.
