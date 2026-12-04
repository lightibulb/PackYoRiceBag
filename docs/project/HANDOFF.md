# Handoff, 2026-12-03 (P1.1c batch 3, P11C-04)

Phase, branch, last commit: P1.1c (auth and sessions), main.
Task in progress and stopping point: P11C-04 rate limiting + lockout authored. Nothing
installed or executed.
What works: files are complete; syntax not yet executed.
What is broken or failing tests: nothing executed. Dependencies and PostgreSQL absent.
Decisions made this session: in-process token bucket for rate limiting (per ADR-010);
DB-backed lockout columns on iam.user; timing-equalized login; route commits on
AuthenticationError to persist the failure counter.
Files mid-edit: none.
Environment notes: Python 3.14.10, no PostgreSQL, no libpq, no Rust, venv not created.
Next concrete step: python -m venv .venv && source .venv/bin/activate, then
python -m pip install -e ./backend[dev], then run alembic upgrade head (applies 0001 and
0002), then bash scripts/check.sh.
Read-first list: STATUS.md, this file, docs/project/P1.1c-AUTH-SESSIONS.md,
backend/src/pyrb/modules/iam/application/rate_limit.py, auth_service.py.
