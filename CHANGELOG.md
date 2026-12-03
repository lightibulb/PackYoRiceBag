# Changelog

## Unreleased
### Added
- P1.1 application foundation: FastAPI app factory, PYRB_-prefixed validated configuration,
  structured JSON logging with correlation ids and redaction, RFC 9457 problem+json errors,
  /healthz and /readyz, SQLAlchemy 2.0 sync engine/session foundation (PostgreSQL 17,
  READ COMMITTED), Alembic wiring with zero revisions, pytest foundation, quality scripts,
  CI skeleton, continuity docs, ADR-016 (Proposed).

### Deliberately not added
- No business modules, no business tables, no authentication, no frontend scaffold.
- No uuid6 dependency: ADR-P0F1-001 is still Proposed (P0.F.2/03), so platform/ids.py is deferred.
