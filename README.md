# PackYoRiceBag (pyrb)

Rice-mill ERP. Modular monolith: FastAPI (sync) + SQLAlchemy 2.0 + PostgreSQL 17.

Current phase: P1.1 - application foundation. No business functionality exists yet.

## Authority (read in this order)
1. Accepted ADRs - docs/adr/ index and docs/architecture/P0.1/adr/ founding set
2. docs/architecture/P0.1 architecture, P0.2 repository, P0.3 database, P0.4 quality
3. docs/project/STATUS.md - the only living state tracker
4. docs/project/HANDOFF.md - how to resume right now

## Quick start
See docs/guides/getting-started.md.

## Layout
- backend/src/pyrb/ - application (platform kernel only at P1.1)
- backend/tests/ - unit / integration / architecture (real PostgreSQL)
- backend/alembic/ - single migration history
- scripts/ - dev and quality entrypoints
- docs/ - authority, continuity, guides
