# D1. P0.1-P0.3 Decision Extraction

| Source | Decision | Status | P0.4 consequence |
|---|---|---|---|
| P0.1 ADR-002 | Python 3.12 + FastAPI SYNC def endpoints; SQLAlchemy 2.0 sync | Accepted | pytest sync tests; no async DB test mode; TestClient against app factory |
| P0.1 ADR-003 | React 18 + TS + Vite; TanStack Query; RHF+Zod | Accepted | Vitest + React Testing Library; no SSR test harness |
| P0.1 ADR-004 / P0.3 DB-001 | PostgreSQL 17 target, 16 fallback; pin pending | RESOLVED: PG 17 (P0.F.1) | CI PG service MUST match pinned major exactly |
| P0.1 ADR-005 / P0.2 D6 | 14 modules + platform; facade-only imports | Accepted | architecture tests are blocking gates |
| P0.1 ADR-007 / P0.3 DB-006 | hybrid inventory ledger + balances; zero drift | Accepted | reconciliation tests mandatory; drift tolerance zero |
| P0.1 ADR-008 / P0.3 DB-008 | journal balance via app + DEFERRED constraint trigger | Accepted, proof gate | trigger proof tests are release-blocking |
| P0.1 ADR-009 / P0.3 DB-009 | READ COMMITTED + ordered row locks | PROPOSED, proof gate | concurrency suite is the acceptance gate |
| P0.1 ADR-010 | PG sessions; cookie+CSRF; Argon2id; RBAC module:action; SoD | Accepted | auth/authz/SoD negative tests mandatory |
| P0.1 ADR-011 / P0.3 D12 | Alembic hand-reviewed; expand-contract | Accepted | migration tests on real PG; irreversible documented |
| P0.1 ADR-012 | PG outbox + jobs; SKIP LOCKED; inbox dedup | Accepted | worker/outbox idempotency tests |
| P0.1 ADR-013 / P0.3 DB-012 | single-host Compose; profile undecided; nightly dumps | Proposed | restore-drill verification is manual gate |
| P0.1 ADR-014 / P0.3 DB-010 | app-layer scoping + composite org FKs; RLS deferred | Accepted | cross-org negative tests at DB and API layers |
| P0.1 ADR-015 | policies configurable; values deferred | Accepted principle | tests supply explicit policy inputs; never assume local practice |
| P0.2 D2/D4 | monorepo; backend/tests/{unit,integration,concurrency,architecture,fixtures} | Accepted | D4 maps categories to these paths |
| P0.2 D12 | real PG mandatory; SQLite forbidden for invariants; ruff/mypy/import-linter; Playwright CI-only | Accepted | D3/D14/D15 binding |
| P0.2 D13 | AI agent contract; implementation + handoff reports | Accepted | D16 extends with test evidence |
| P0.3 D4 | NUMERIC money 18,2; qty 18,3; rates 18,6; Decimal only | Accepted | decimal-exact assertions; no float tolerance |
| P0.3 D16 | invariant test catalogue; proof gates | Accepted | D7/D8 expand into executable catalogue |

## Constraints that shape this phase
- Termux cannot run Docker or Playwright browsers [V]. Local gates are a strict subset; CI is the
  authoritative full-gate environment. Never claim local execution of CI-only suites.
- CI must never hold production credentials.
- Unresolved policy values (moisture, katoti, tax, loss bands, rounding, AVCO backdating) are [O].
  Tests must use explicitly supplied policy fixtures, not invented local defaults.

## Open items carried into P0.4
PG major pin; ADR-009 concurrency proof; ADR-008 trigger proof; host profile; retention law;
tax numbering; AVCO backdating policy; loss bands; commercial rounding values.
