# D14. CI/CD Architecture (GitHub Actions, per P0.2 D2)

Specification only — no YAML produced in this phase.

## Triggers
- pull_request to main: full PR gate.
- push to main: full gate + artifacts.
- tag v*: release gate (adds E2E, build/image verification, release evidence bundle).
- schedule (nightly): perf trend, dependency scans, migration-from-clone check, backup restore drill
  reminder job (manual verification recorded).
- workflow_dispatch: manual run with optional marker selection (never bypasses release gates).

## Stages (fast fail first; expensive gated on prerequisites)
    1  checkout + runtime setup (Python pinned, Node pinned, PG service at PostgreSQL 17)
    2  dependency install from locks + cache restore
    3  format check (ruff format --check) + lint (ruff) + eslint
    4  static types (mypy) + tsc --noEmit
    5  architecture tests (import-linter, commit ownership, error contract)
    6  backend unit tests (no DB)
    7  frontend unit tests (Vitest)
    --- parallel group above where independent ---
    8  migration validation (fresh DB upgrade chain; drift check)
    9  integration + db tests (real PG)
    10 concurrency suite (real PG, isolated DB, repeat N)
    11 security suite + pip-audit + npm audit + bandit
    12 OpenAPI drift (export + regenerate client, diff must be empty)
    13 build verification (backend package, frontend production build)
    14 DB privilege tests (reporting read-only; module role grants)
    15 E2E Playwright (release candidates and main; PR optional to save minutes)
    16 final acceptance gate (assert mandatory markers ran; zero unexpected skip/xfail)

Parallelization: 3-7 run concurrently; 8 precedes 9/10/14; 10 and 15 are the expensive tail. Expensive
stages never run before cheap gates pass, but ALL mandatory stages must pass for release — cost
saving never weakens the release gate.

## Environment management
Python 3.12.x pinned; Node LTS pinned; PostgreSQL major EXACTLY matching the production pin
(P0.3 DB-001). Dependencies from requirements.lock and package-lock.json (no floating installs).
Caches keyed by lockfile hash; invalidated automatically on lock change. Env vars are non-secret test
config only. Secrets: CI holds NO production credentials; deploy secrets live in a protected
environment used only by the release job, never exposed to PR runs from forks. Test DB created per
worker and torn down at job end. Artifacts: junit/coverage reports, hypothesis failure examples,
Playwright traces, perf results, OpenAPI schema, build outputs; retention 14 days [A], release
evidence bundle retained longer.

## Failure reporting
Job summaries list failed tests with node ids, marker set executed, and skip/xfail inventory.
A flaky test is a defect (D15), not a reason to re-run until green.
