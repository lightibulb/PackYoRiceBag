# D3. Testing Framework and Toolchain

## Backend (Python 3.12, sync FastAPI + SQLAlchemy 2.0)
| Tool | Purpose | Justification | Notes |
|---|---|---|---|
| pytest | runner, fixtures, parametrization | approved P0.1; sync-first fits sync stack | strict markers; strict config |
| pytest-cov | coverage measurement | visibility, not proof | branch coverage on |
| hypothesis | property-based invariants | ledger/mass-balance/rounding properties (P0.1) | deterministic seed profile in CI |
| pytest-xdist | parallel workers | speed on CI | concurrency tests NOT parallelized blindly; own DB per worker |
| pytest-timeout | hang detection | deadlocks must fail, not hang | per-test timeout |
| unittest.mock (stdlib) | external port doubles only | no extra dep | never mock PG behaviour under test |
| httpx / FastAPI TestClient | API tests | sync client matches sync app | real DB behind it |
| ruff | lint + format | P0.2 gate | includes bugbear/security-ish rules |
| mypy | static types | P0.2 gate; strict on domain/platform | |
| import-linter | layer/module contracts | P0.2 gate | |
| pip-audit | dependency vulnerabilities | P0.2 gate | high/critical block |
| bandit | Python static security | cheap SAST signal | findings triaged, not gospel |

Rejected initially: pytest-asyncio (no async DB paths approved); testcontainers (Docker unavailable
in Termux; CI uses a PG service container instead); mutmut/cosmic-ray mutation testing (slow,
solo-dev cost) — DEFERRED, revisit for finance/costing cores only if defect escapes recur.

## Frontend (React 18 + TS + Vite)
| Tool | Purpose |
|---|---|
| Vitest | unit/component runner (Vite-native) |
| React Testing Library | behaviour-level component assertions |
| jsdom | DOM environment |
| @testing-library/user-event | realistic interaction |
| eslint + typescript (tsc --noEmit) | lint and types |
| npm audit | dependency vulnerabilities |
| axe-core (via vitest-axe or Playwright) | accessibility assertions on core forms |

## End-to-end
Playwright (P0.1 approved). Runs in CI ONLY [V: browsers unavailable in Termux]. Six workflows (D9).
Traces, screenshots, and video retained on failure.

## Database provisioning
CI: PostgreSQL 17 service container. No implicit PostgreSQL 16 fallback; changing the major requires a superseding ADR and a full proof-suite run.
Local Termux: native PG cluster via pg_ctl. Per-worker template database created from migrated
schema; each test gets a transaction-scoped or truncation-scoped clean slate (D13).
SQLite is FORBIDDEN for any invariant/concurrency/constraint/migration test (P0.2 D12, P0.3 D16).

## Version pinning
Exact versions locked (requirements.lock via pip-tools; package-lock.json). Tool versions bumped
deliberately with a green full pipeline, never implicitly.
