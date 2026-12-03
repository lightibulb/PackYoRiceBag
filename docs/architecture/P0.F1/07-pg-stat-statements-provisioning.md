# pg_stat_statements Provisioning (authoritative procedure)

Two distinct steps are mandatory.

1. **Server preload configuration**
   Add `pg_stat_statements` to `shared_preload_libraries`, preserving any existing
   entries. A full PostgreSQL server restart is required. Reload/SIGHUP is not enough.
   Verify with `SHOW shared_preload_libraries;`.

2. **Database extension installation**
   In each database where statistics are required, run
   `CREATE EXTENSION IF NOT EXISTS pg_stat_statements;`.
   Treat this as a privileged provisioning/migration operation. Do not assume that
   granting ordinary `CREATE` on a database is sufficient: `pg_stat_statements` is
   an untrusted extension and installation requires a superuser (or an explicitly
   authorized provisioning mechanism supported by the deployed PostgreSQL version).

3. **Query identifier support**
   Verify `compute_query_id` is enabled (`auto` or `on`) for the deployment.
   `pg_stat_statements` needs query identifiers to aggregate statements. Record the
   effective setting with the deployment evidence.

4. **Configuration reload/restart**
   `pg_stat_statements.max` is a postmaster-start setting and requires a full restart.
   `pg_stat_statements.track` and `pg_stat_statements.track_planning` are reloadable
   configuration settings. Do not group all extension GUCs under one reload rule.

Verification:
```sql
SHOW shared_preload_libraries;
SHOW compute_query_id;
SHOW pg_stat_statements.max;
SELECT extname FROM pg_extension WHERE extname = 'pg_stat_statements';
SELECT count(*) FROM pg_stat_statements;
```

Provisioning must be verified independently in CI, local development, and production.
Never claim the extension is enabled merely because the package or dependency is listed.
