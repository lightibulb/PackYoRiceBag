-- Batch D3 operational provisioning.
--
-- Run as the MIGRATION/OWNER role, not as the application runtime role.
--
-- The application runtime role must not own audit.event and must hold only
-- SELECT and INSERT. Triggers are defense in depth; privileges are the primary
-- guarantee. A superuser or the table owner can still bypass both, so the runtime
-- role must never be either.
--
--   psql -v runtime_role=pyrb_app -f scripts/provision-audit-privileges.sql

GRANT USAGE ON SCHEMA audit TO :runtime_role;
GRANT SELECT, INSERT ON audit.event TO :runtime_role;
REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON audit.event FROM :runtime_role;
REVOKE ALL ON SCHEMA audit FROM PUBLIC;
