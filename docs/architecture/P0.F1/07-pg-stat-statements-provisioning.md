# P0.F.1 Task H - pg_stat_statements Provisioning (T-06)

TWO distinct steps, both required:
1. Server config: shared_preload_libraries = 'pg_stat_statements' then FULL RESTART
   (reload/SIGHUP insufficient). [V: pg_stat_statements docs]
2. Database DDL: CREATE EXTENSION IF NOT EXISTS pg_stat_statements; (superuser or
   CREATE privilege). Registers SQL objects in the target DB.

Verify: SELECT * FROM pg_extension WHERE extname='pg_stat_statements';
        SELECT count(*) FROM pg_stat_statements;
Optional GUCs (reload only): pg_stat_statements.max/track/track_planning.

Environments: Compose (conf mount + restart; extension via migration/init);
VPS (verify SHOW shared_preload_libraries; ALTER SYSTEM + restart if missing);
on-prem (edit conf + systemctl restart); Termux (conf + pg_ctl restart);
CI (service container conf override; extension in first migration/conftest).

NOT enabled merely by appearing in a dependency list. Both steps must be verified.
