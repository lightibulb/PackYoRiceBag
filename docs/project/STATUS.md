# Project Status

Current phase: P1.2 users, roles and permissions - batch 4 authored, NOT executed.
Last completed phase: P1.1c authentication and sessions (authored, gates not run).
Current scope: authorization foundation only. No business modules.
Approved decisions: ADR-001..008, 010..012, 014, 015; DB-002..008, 010, 011, 014;
QA-001..006, 008; ADR-017; ADR-018; ADR-019.
Proposed or deferred: ADR-009, ADR-013, ADR-016, ADR-P0F1-001, DB-009, DB-012,
DB-013, QA-007, QA-009.
Open issues: see OPEN-ISSUES.md (R-xx, DB-R-xx, ENV-xx, DOC-xx, P11C-xx, P12-xx).
Known failures: ruff F821 EscalationDeniedError was reported by the owner and is
fixed in batch 4. No test suite has been executed by the agent.
Next task: run ruff check, mypy, pytest unit/architecture; then install PostgreSQL 17,
run alembic upgrade head, and run the db-marked suites.
Environment: Termux, Python 3.14.10, ruff is a Termux binary (call ruff, not python -m ruff).
