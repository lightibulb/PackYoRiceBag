# Production deployment artifacts (D11)

**Status: deployment artifacts complete; D11 live ingress verification
VERIFIED (2026-12-30).** The Render frontend (`pyrb-web`) is publicly deployed at
`https://pyrb-web.onrender.com`; `pyrb-web`, `pyrb-api`, and `pyrb-worker` are
live on commit `c9c37ee` after the provisioning remediation (`401adf8`,
`REMEDIATION.md`). The live probe exited `0` with
`http_status=413 host=pyrb-web.onrender.com loopback=False` and
`INGRESS_VERIFIED` (no application problem code). Render `pyrb-api` is a private
service with no public URL and `pyrb-postgres` has `ipAllowList: []`. Re-run the
probe after any ingress configuration change. ADR-013's host profile (cloud
VPS vs on-prem mini-PC + UPS) also remains Proposed; this single-host topology
is identical for either profile. An **additional Render Blueprint target** is
documented below; it does not replace the Compose stack.

## Topology

One Docker Compose stack on one host (ADR-013):

    Internet -> Caddy (80/443, HTTPS, 1 MiB request-body limit) -> app:8000 (private)
                                              worker (same image, private)
                                              postgres:17 (private)

- `postgres`: PostgreSQL 17 with a persistent `pyrb_pgdata` volume; no host port.
- `migrate`: one-shot image run that applies `alembic upgrade head` as the owner
  and then runs `scripts/provision_ci_roles.py` to create/grant least-privilege
  `pyrb_app` and `pyrb_report` roles.
- `app`: single uvicorn worker (`--workers 1`), production settings, using the
  `pyrb_app` role. Port 8000 is **not published to the host**; only the private
  Compose network can reach it. Proxy headers are accepted only from Caddy's
  fixed private IP `172.30.0.10`.
- `worker`: minimal worker entrypoint (`python -m pyrb.worker`) that validates
  config/database connectivity and waits for `SIGTERM`. No outbox/job queue or
  scheduled handlers are implemented yet; the daily retention cron/CLI remains
  the operational path (see `docs/guides/getting-started.md`).
- `caddy`: the sole host-published service (80/443 TCP and 443 UDP). Built from
  `deploy/Dockerfile.caddy`, it obtains the HTTPS certificate automatically for
  `PYRB_SITE_ADDRESS`, enforces the 1 MiB outer body limit, serves the compiled
  frontend SPA with history fallback, and proxies `/api/*`, `/healthz`, and
  `/readyz` to `app:8000` over the private network.

Artifacts:

- `Dockerfile` — non-root application image using runtime-only locked dependencies (`backend/requirements.prod.lock`); CI still audits the full development lock.
- `deploy/Dockerfile.caddy` — multi-stage frontend build + Caddy ingress image.
- `.dockerignore` — keeps secrets, tests, and local artifacts out of the image.
- `docker-compose.yml` — single-host stack with fixed Caddy IP and private app.
- `deploy/Caddyfile` — production Caddy config (HTTPS + 1 MiB + SPA serving + API proxy + security headers).
- `deploy/Caddyfile.example` — standalone reverse-proxy template.
- `.env.example` — required Compose secrets/domain placeholders.
- `backend/src/pyrb/worker.py` — minimal worker entrypoint.
- `deploy/systemd/` — optional host timers/services and scripts for daily
  retention, nightly encrypted backup, and D11 ingress verification. Each job
  records an append-only audit heartbeat for the `/operations` console.
- `scripts/record_ops_heartbeat.py` — service-actor heartbeat CLI using the
  least-privilege `pyrb_app` database URL; never prints credentials.

## Prerequisites

1. Docker Engine with Compose v2 on the chosen host.
2. Public DNS `A`/`AAAA` record for `PYRB_SITE_ADDRESS` pointing to the host;
   inbound TCP 80 and 443 (and optionally UDP 443 for HTTP/3) reachable so
   Caddy can complete automatic HTTPS.
3. A `.env` file created from `.env.example`, with all placeholders replaced.
   Use URL-safe secrets (the template documents the generator) and `chmod 600
   .env`. Never commit it.
4. Choose the deployment profile only after the ADR-013 site survey; do not
   treat this artifact set as a completed production deployment.

## First deployment

From the repository root on the host:

    cp .env.example .env
    # edit .env (real domain and strong distinct secrets)
    chmod 600 .env
    docker compose config
    docker compose up -d --build
    docker compose ps

The `migrate` service runs before `app`/`worker`; `app` becomes healthy when
`/readyz` confirms PostgreSQL readiness; Caddy starts after `app` is healthy.
`/healthz` remains the database-independent liveness probe. Check the stack:

    docker compose logs --tail=100 migrate app worker caddy
    curl -fsS "https://${PYRB_SITE_ADDRESS}/healthz"
    curl -fsS "https://${PYRB_SITE_ADDRESS}/readyz"

Create the first installation/admin once after migrating. The bootstrap command
prompts twice through an interactive TTY (or reads `PYRB_BOOTSTRAP_PASSWORD`
when explicitly provided to that one-shot container); do not put the password in
shell history on a shared host:

    docker compose run --rm app python -m pyrb.modules.iam.bootstrap \
      --login owner@example.com --name Owner \
      --org-code MILL01 --org-name 'My Mill'

## Upgrades and restarts

Take a verified encrypted database backup immediately before every production
migration (see `docs/guides/backup-recovery.md`):

    git pull
    docker compose build
    # backup postgres using docs/guides/backup-recovery.md
    docker compose run --rm migrate
    docker compose up -d app worker caddy

The `migrate` command is idempotent for migrations and role provisioning. Keep
the `.env` secrets stable across upgrades; rotating them requires re-running the
migrate service so the role passwords match the app connection URL. If a
migration fails, keep the app stopped and follow the failed-migration recovery
section of `docs/guides/backup-recovery.md`; do not use downgrade as a
production rollback strategy.

## Scheduled D10/D1 retention

The worker process does not register a scheduler. The practical single-host
path is the checked-in systemd timer, which runs the retention CLI and records
a service heartbeat visible in the operator console `/operations`:

    # 1. Configure the host .env (chmod 600) with the optional operational keys:
    #    PYRB_ORGANIZATION_ID, PYRB_BASE_URL, PYRB_LOGIN, PYRB_PASSWORD,
    #    PYRB_RETENTION_DAYS (default 30)
    sudo cp deploy/systemd/pyrb-retention.service /etc/systemd/system/
    sudo cp deploy/systemd/pyrb-retention.timer /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now pyrb-retention.timer
    systemctl list-timers pyrb-retention.timer
    journalctl -u pyrb-retention.service

Equivalent cron entry if systemd is unavailable:

    15 3 * * * cd /srv/pyrb && set -a && . ./.env && set +a && \
      deploy/systemd/run-retention.sh >> /var/log/pyrb-retention.log 2>&1

The call applies D1 retryable-row purging and D10 fixed 90-day abandonment
expiration together. Use a secret-injected environment rather than shell
history on shared hosts; the scripts forward `PYRB_BASE_URL`, `PYRB_LOGIN`, and
`PYRB_PASSWORD` to `docker compose run` by environment variable name, never as
command-line values. A run always records a service heartbeat (success or
failure) in the audit trail, while a manual UI run records audit history only
when it purges or expires data. Operators can also run retention manually from
`/operations` (requires `mdm:imports.retention.manage`).

### Free hosted option: GitHub Actions scheduled retention (no paid Render Cron)

The repository includes `.github/workflows/retention.yml`, which runs daily at
`03:15 UTC` (or manually via `workflow_dispatch`) using the public HTTPS
frontend and `scripts/run_scheduled_retention.py`:

1. Create a dedicated operator user/role holding only
   `mdm:imports.retention.manage` plus `audit:events.read` if needed for viewing
   status; do not use an organization-owner account for automation.
2. Add GitHub repository secrets `PYRB_LOGIN`, `PYRB_PASSWORD`, and
   `PYRB_ORGANIZATION_ID`. Optionally set repository variables
   `PYRB_BASE_URL` (default `https://pyrb-web.onrender.com`) and
   `PYRB_RETENTION_DAYS` (default `30`).
3. The script logs in, invokes the authenticated retention endpoint, and records
   the success/failed heartbeat through the authenticated
   `POST /api/v1/operations/heartbeat` route (requires the same retention
   capability and accepts only `kind=retention`; backup/restore/ingress evidence
   cannot be fabricated through this route).
4. Trigger `workflow_dispatch` once and verify the Actions run succeeded and
   `/operations` shows a fresh retention heartbeat. GitHub Actions scheduled
   workflow failure notifications provide a free failure alert.

No paid Render Cron Job or external scheduler account is required. An external
free cron or paid Render Cron Job remains an optional alternative if the repo
is private and its Actions minutes are constrained.

## Monitoring and observability

- Liveness: `GET /healthz` (never touches PostgreSQL).
- Readiness: `GET /readyz` (returns 503 when PostgreSQL is unavailable).
- Logs: structured JSON on stdout/stderr for `app` and `worker`; collect them
  with the host log stack and configure retention/rotation.
- PostgreSQL: Compose preloads `pg_stat_statements` and the first-time init
  script creates the extension. Verify with `SHOW shared_preload_libraries;`,
  `SHOW compute_query_id;`, and `SELECT count(*) FROM pg_stat_statements;`
  (see `docs/architecture/P0.F1/07-pg-stat-statements-provisioning.md`).
- **Operations console:** `/operations` (permission `audit:events.read`) shows
  live database/observability checks, retention/backup/restore/D11 heartbeat
  freshness, active-branch warning, and the assurance runbook guidance. Missing
  heartbeats render as `Never recorded`; the API never fabricates success.
- **Recording operator evidence:** after a restore drill or manual ingress
  verification, record a heartbeat through the app image (no secrets printed):

      docker compose exec -T app python /app/scripts/record_ops_heartbeat.py \
        --org-id <organization-uuid> --kind restore_drill --outcome success \
        --detail "scratch restore YYYY-MM-DD; RTO measured; smoke checks passed"

  Kinds are `retention`, `backup`, `restore_drill`, and `ingress`; outcomes are
  `success` or `failed`. The systemd backup/retention/ingress jobs record these
  automatically.
- External uptime/error alerting is an infrastructure-owner prerequisite
  (ADR-016): configure alerts on `/healthz`, `/readyz`, HTTP 5xx logs, disk
  space, PostgreSQL availability, and missed nightly backups/retention
  heartbeats. No Prometheus stack is bundled in this repository; do not claim
  production observability until the external monitor and alert routing are
  verified. The `/operations` page is an evidence surface, not an alert
  delivery system.
- **Free monitoring alternative:** free tiers (verify current limits) can cover
  basic production alerting at no cost:
  - external HTTPS monitor (e.g. UptimeRobot or Better Stack free) for
    `https://pyrb-web.onrender.com/healthz` and `/readyz`;
  - dead-man's-switch (e.g. Healthchecks.io free) pinged on successful
    backup/retention runs and alerting on missing nightly pings;
  - email + Discord/Slack webhook alert destination (free) and GitHub Actions
    failure notifications for the scheduled retention workflow;
  - Render deploy failure notifications/log inspection.
  Test one real alert delivery, record the monitor URLs/alert destination and
  test timestamp in the operator log, and update `/operations` heartbeats after
  real backup/retention/restore runs. Paid SMS/on-call escalation or long
  retention is optional and not required for the free path.

## Trusted proxy/client-IP contract (P11C-11)

- Caddy is the only service with published ports; port 8000 is not exposed on
  the host.
- The app listens on the private Compose network and runs exactly **one**
  uvicorn worker with `--proxy-headers --forwarded-allow-ips 172.30.0.10`.
- Caddy's default reverse-proxy behavior ignores untrusted incoming forwarding
  headers and sets the client address from the real connection; do not publish
  the app or add untrusted proxies.
- The in-process login rate limiter is per-worker; do not raise `--workers` or
  add app replicas without shared limiter storage and an Accepted ADR. DB-backed
  failed-login throttling (`iam.login_throttle`) is shared through PostgreSQL.

For a non-Compose host process, the equivalent contract remains
`--host 127.0.0.1 --workers 1 --proxy-headers --forwarded-allow-ips 127.0.0.1`
with Caddy on the same host.

## Render (additional deployment target)

Render is an **additional** deployment target. `render.yaml` defines a Render
Blueprint for the same repository; `docker-compose.yml` and the Compose
workflow above remain supported and unchanged. All Render resources are kept in
one region (`oregon`) so the private network and managed PostgreSQL work. Only
`pyrb-web` is internet-facing; the API and worker are private Render services.

    Internet -> Render edge (managed TLS, Cloudflare; injects CF-Connecting-IP)
             -> pyrb-web (Caddy web service on $PORT, 1 MiB limit, SPA + /api proxy)
             -> Render private network -> pyrb-api (pserv, single uvicorn worker)
                                     -> pyrb-worker (worker, same app image)
                                     -> pyrb-postgres (Render Postgres 17, private only)

Artifacts:

- `render.yaml` — Blueprint with `pyrb-postgres` (PostgreSQL 17, `ipAllowList:
  []`, private connection string only), the `pyrb-secrets` env group
  (`generateValue: true` for `PYRB_APP_PASSWORD` and `PYRB_REPORT_PASSWORD`),
  public `pyrb-web`, private `pyrb-api` (`pserv`), and `pyrb-worker`.
- `deploy/render/Caddyfile` — Render-specific Caddy config: `auto_https off`
  (Render manages public TLS), listens on `:{$PORT:10000}`, keeps the 1 MiB
  `request_body` ceiling, serves `/srv/frontend`, proxies `/api/*`, `/healthz`,
  and `/readyz` to `http://{$PYRB_API_UPSTREAM}`, and rewrites forwarding
  headers for the client-IP contract below.
- `scripts/render_entrypoint.py` — entrypoint adapter baked into the images. It
  normalizes Render's `postgresql://` connection string to
  `postgresql+psycopg://`, runs migrations and role provisioning for the API
  pre-deploy, builds the least-privilege `pyrb_app` URL for API/worker/bootstrap
  and removes owner/report/role/bootstrap secrets before `exec` (the bootstrap
  command keeps `PYRB_BOOTSTRAP_PASSWORD` only for its own process). It accepts
  the Blueprint `PYRB_RENDER_OWNER_URL` or Render's standard `DATABASE_URL`
  owner connection string. Its `default` command selects `serve` for Render
  web/private services and `worker` for Render workers (using documented
  `RENDER`/`RENDER_SERVICE_TYPE`), while non-Render local containers keep the
  loopback-only single-worker default.
- `deploy/Dockerfile.caddy` copies both Caddyfiles and a default entrypoint
  (`deploy/caddy-entrypoint.sh`): Compose runs `/etc/caddy/Caddyfile`, while
  Render (`RENDER=true` or `PYRB_API_UPSTREAM` set) runs
  `/etc/caddy/render.Caddyfile` even if the Dashboard Docker Command is unset.
  `Dockerfile` copies the Render entrypoint and defaults to
  `python /app/scripts/render_entrypoint.py default`, gives the non-root `pyrb`
  user a shell and `/app/.ssh` (0700) for Render Shell/SSH operator access, and
  runs no SSH server.

Render's Blueprint still sets explicit `dockerCommand`/`preDeployCommand`
values; the image defaults are a fallback for deployments where Docker Command
is not applied. If an API log shows direct
`uvicorn pyrb.main:create_app` startup and
`pydantic ... DatabaseSettings ... url Field required`, the service is running
the old/default command without the Render entrypoint: redeploy the current
commit, confirm the service is managed by the Blueprint (so
`PYRB_RENDER_OWNER_URL`, role passwords, and the pre-deploy migrate step are
applied), and do not fix it by pointing the app at owner credentials or
skipping migrations.

### Render prerequisites and plans

1. A Render account/workspace linked to the GitHub repository, with the
   Blueprint created from `main`. Review the plans/region before applying.
2. The Blueprint intentionally uses paid plans: `0.5c-512mb` for the web, API,
   and worker services and `0.1c-256mb` for PostgreSQL. Private services and
   pre-deploy commands require paid services, and free Render Postgres expires
   after 30 days without backups. Confirm current pricing, plan limits, and
   backup/PITR retention in Render before production use. Keep the database and
   all services in the same region.
3. Render managed TLS terminates HTTPS at the Render edge for the generated
   `onrender.com` hostname and custom domains; Caddy never runs ACME. Add a
   custom domain in the Render Dashboard (service **Settings → Custom Domains**)
   or via the Blueprint `domains` field. Keep the generated domain and/or add
   the required DNS records as Render instructs.
4. Do not add public IP ranges to `pyrb-postgres`: `ipAllowList: []` blocks all
   public connections and internal connections use the Blueprint
   `fromDatabase` `connectionString` over the private network. Do not manually
   switch the database's default user to a Render-managed credential without
   planning ownership: Blueprint `fromDatabase` references follow the default
   user, and migrations/roles must remain owned consistently. Keep secrets out
   of git; the env group generates role passwords and the owner connection
   string comes from `fromDatabase`.
5. Render injects service environment variables as Docker build arguments. The
   project Dockerfiles do not declare `ARG` for any secret and never copy
   credentials into layers; do not add secret `ARG` instructions. When the
   Render CLI is installed, `render blueprints validate render.yaml` validates
   the Blueprint before syncing.

### First Render deployment

1. Push the repository (including `render.yaml`) and create/sync the Blueprint
   in Render. Render builds `pyrb-web` from `deploy/Dockerfile.caddy` and
   `pyrb-api`/`pyrb-worker` from the root `Dockerfile`, and provisions
   `pyrb-postgres` and the `pyrb-secrets` env group.
2. `pyrb-api` has a `preDeployCommand`:
   `python /app/scripts/render_entrypoint.py migrate`. It runs in a separate
   paid instance after the image build and before the API starts, with
   `PYRB_RENDER_OWNER_URL` (from `fromDatabase`), `PYRB_APP_PASSWORD`, and
   `PYRB_REPORT_PASSWORD`. It normalizes the URL, runs
   `python -m alembic upgrade head` from `/app/backend`, then runs
   `/app/scripts/provision_ci_roles.py` to create/validate least-privilege
   `pyrb_app`/`pyrb_report` roles. If migration or provisioning fails the
   deployment does not start the new API. Inspect the pre-deploy log, fix the
   cause, and redeploy; never bypass provisioning by running the app as the
   owner.
3. **Verify Render PostgreSQL role prerequisites before relying on the deploy.**
   Render managed PostgreSQL does not grant SUPERUSER. On 2026-12-30 Render
   PostgreSQL logs confirmed why reruns failed: the previous provisioning
   script issued `ALTER ROLE ... NOSUPERUSER NOCREATEDB NOCREATEROLE
   NOBYPASSRLS NOINHERIT` on existing roles, and PostgreSQL rejected changing
   the superuser-only attribute with SQLSTATE `42501` (`permission denied to
   alter role` / `Only roles with the SUPERUSER attribute may change the
   SUPERUSER attribute`). The first deploy had succeeded because it used
   `CREATE ROLE`; every rerun took the existing-role branch. The repository fix
   (`401adf8`) validates existing roles before changing anything, updates only
   `LOGIN PASSWORD` for existing roles, and sends client-side SCRAM-SHA-256
   verifiers so plaintext passwords are not written to PostgreSQL logs.

   The provisioning identity still needs `CREATEROLE` (or superuser) to create
   missing roles and, for existing roles on PostgreSQL 16+, `ADMIN OPTION`
   (automatically granted to the `CREATEROLE` role that created them). Because
   `ipAllowList: []` blocks external database clients and the app image does
   not install `psql`, run the checks from a Render Shell/SSH session on
   `pyrb-api` using Python and `PYRB_RENDER_OWNER_URL` (never print the URL):

       python - <<'PY'
       import os
       from sqlalchemy import create_engine, text
       from sqlalchemy.engine import make_url

       url = make_url(os.environ["PYRB_RENDER_OWNER_URL"]).set(
           drivername="postgresql+psycopg"
       )
       engine = create_engine(url)
       with engine.connect() as conn:
           rows = conn.execute(text(
               "SELECT current_user, rolsuper, rolcreaterole, rolcreatedb "
               "FROM pg_roles WHERE rolname = current_user"
           ))
           for row in rows:
               print(row)
       engine.dispose()
       PY

   If `rolcreaterole` is false (and `rolsuper` is false), provisioning cannot
   create missing roles and will fail with SQLSTATE `42501`; do not point
   `PYRB_DATABASE__URL` at the owner or grant superuser as a workaround. Treat
   this as a deployment blocker and resolve the database role privilege with
   Render support/an approved mechanism, or use the Compose target. Provisioning
   failures now print `phase=... operation=... sqlstate=... detail=...` with
   credentials redacted; use that diagnostic instead of exposing SQL parameters
   or connection strings. After a successful pre-deploy, verify the runtime
   roles (all privilege flags must be false, login true) by running this query
   with the same Python/SQLAlchemy pattern:

       SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
              rolinherit, rolcanlogin
       FROM pg_roles WHERE rolname IN ('pyrb_app', 'pyrb_report');

4. Verify the deployment. Render's web health check is `/healthz` through
   `pyrb-web`; `/readyz` verifies PostgreSQL readiness. `pyrb-api` is a private
   service with no public URL; do not expose it publicly. On first deploy
   `pyrb-worker` may race ahead of API role provisioning; if its startup check
   fails, restart/redeploy the worker after the API pre-deploy succeeds. The
   worker does not schedule jobs (see retention below).
5. Create the first installation/admin once after migration succeeds. Use a
   Render Dashboard Shell or SSH session on the paid `pyrb-api` private service
   (prefer an ephemeral instance, e.g. `render ssh <service-id> --ephemeral`, so
   the live API instance is untouched). The session is an interactive TTY; run
   the helper so it builds the least-privilege `pyrb_app` connection and strips
   owner/report secrets before running the bootstrap:

       python /app/scripts/render_entrypoint.py bootstrap \
         --login owner@example.com --name Owner \
         --org-code MILL01 --org-name 'My Mill'

   The prompt reads the password twice through an interactive TTY. If a
   one-shot non-interactive environment is unavoidable, inject
   `PYRB_BOOTSTRAP_PASSWORD` for that single command only; never put passwords
   in shell history or commit them. The helper removes that variable from
   API/worker/migrate environments. If Shell/SSH is unavailable in the
   workspace, treat bootstrap as blocked and run it only from a temporary
   same-region Render service on the private network with the least-privilege
   `pyrb_app` URL; never use owner credentials or open public database access.
   Do not automate bootstrap on every deploy.

### Render upgrades, retention, backup, and observability

- Pushes to `main` auto-deploy when CI checks pass (`autoDeployTrigger:
  checksPass`). `pyrb-api`'s pre-deploy runs migrations and role provisioning
  before the new API instance receives traffic; `pyrb-web`/`pyrb-worker` are
  separate Render services. Take a verified backup before production
  migrations. If a pre-deploy fails, the prior deployment remains; do not use
  downgrade as rollback—follow `docs/guides/backup-recovery.md` (restore the
  pre-migration backup/PITR).
- Render-managed paid PostgreSQL supports backups/PITR and logical exports;
  free Postgres does not. Verify actual backup retention and restore behavior
  in Render and keep the backup/recovery runbook authoritative. Because
  `ipAllowList: []` blocks public database clients, use Render's logical
  export/PITR or run `pg_dump`/`pg_restore` from a same-region Render
  service/private network; do not open public database access. Managed backups
  are not a substitute for the required restore drill: `NOT YET REHEARSED`
  remains until a scratch restore is recorded.
- The worker still registers no scheduler. **Recommended free scheduling:**
  use `.github/workflows/retention.yml` with GitHub secrets
  `PYRB_LOGIN`, `PYRB_PASSWORD`, and `PYRB_ORGANIZATION_ID` (see "Free hosted
  option" above); it calls `scripts/run_scheduled_retention.py` and records the
  retention heartbeat through `POST /api/v1/operations/heartbeat`. No paid
  Render Cron Job is needed. If you choose an external scheduler or Render Cron
  instead, inject the same variables and call the same script or record the
  heartbeat through the existing Render entrypoint:

      python /app/scripts/render_entrypoint.py heartbeat \
        --org-id <organization-uuid> --kind retention --outcome success \
        --detail "scheduled retention completed"

  The CLI `heartbeat` command remains the operator path for `backup`,
  `restore_drill`, or `ingress` evidence after a verified backup/PITR check,
  scratch restore drill, or public D11 probe; the HTTP route accepts only
  `retention` heartbeats with the retention capability. The `/operations`
  console displays those heartbeats; an unset or failed heartbeat remains
  visible as missing/failed evidence.
- Render collects service stdout/stderr; the Render Caddyfile enables JSON
  access logs on stdout and the app/worker emit structured logs. Verify `/healthz`
  (liveness), `/readyz` (readiness), Render logs, and external uptime/error
  alerts. `postgresql` metrics are not complete until external monitoring is
  configured (ADR-016).
- `pg_stat_statements` is not provisioned by the Blueprint and must not be
  assumed enabled from Render's supported-extension list. The repository
  procedure (`docs/architecture/P0.F1/07-pg-stat-statements-provisioning.md`)
  requires `shared_preload_libraries` preloading and privileged extension
  creation; Render does not expose postmaster configuration or superuser
  through this Blueprint. Verify the following queries:

      SHOW shared_preload_libraries;
      SHOW compute_query_id;
      SHOW pg_stat_statements.max;
      SELECT extname FROM pg_extension WHERE extname = 'pg_stat_statements';
      SELECT count(*) FROM pg_stat_statements;

  Run these through a Render Shell's Python/SQLAlchemy session (same pattern as
  the role check above) or a temporary same-region service; `psql` is not in
  the image and external DB access is blocked. Record the actual output. If not
  preloaded/installed, treat PostgreSQL query observability as an unverified
  prerequisite and resolve it with Render support/an approved provisioning
  mechanism; do not grant the runtime role elevated privileges.

### Render trusted proxy/client-IP contract

- Render's public ingress sets `CF-Connecting-IP` for every public request and
  rejects caller-supplied `CF-Connecting-IP` with HTTP 403. Private-network
  traffic does not traverse Cloudflare and does not carry that header; Caddy's
  `map` uses `{remote_host}` only when the header is absent.
- `deploy/render/Caddyfile` overwrites `X-Forwarded-For` and `X-Real-IP` with
  the mapped client IP, sets `X-Forwarded-Proto https` and `X-Forwarded-Host`,
  and strips `Forwarded`, `CF-Connecting-IP`, `True-Client-IP`, and
  `X-Client-IP` before proxying to `pyrb-api`. Incoming forwarding headers from
  clients are not passed through.
- `scripts/render_entrypoint.py serve` starts exactly one uvicorn worker with
  `--host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips *`.
  The wildcard is used only because `pyrb-api` is a
  private service with no public ingress and Render does not publish a fixed
  private proxy CIDR/static IP for a narrower allowlist; Caddy sanitizes the
  headers first. Do not expose `pyrb-api` publicly, do not place untrusted
  services in the same workspace private network, and do not add replicas:
  login rate limiting is per-process and scaling requires shared limiter
  storage plus an Accepted ADR (DB-backed failed-login throttling remains shared
  through PostgreSQL). After deploy, verify login audit `client_ip` reflects
  the real public client and confirm the limiter keys on it.
- The client-IP header/edge behavior and Render's private-network boundary
  cannot be exercised in local tests; only static artifact checks and CI Caddy
  validation run here. D11 still requires the live probe below.

### Render D11 verification

After the Render stack is live, run the same public probe against the Render
HTTPS endpoint (generated `onrender.com` hostname or custom domain):

    python scripts/verify_ingress_limit.py --base-url https://<render-domain>

Replace `<render-domain>` with the real public host. The command must exit `0`
with `http_status=413 host=<host> loopback=False` and
`INGRESS_VERIFIED: the deployed ingress rejected the oversized body.` Record
the exact command, exit code, stdout/stderr, deployed commit, Render URL, and
`deploy/render/Caddyfile` with the D11 evidence. From a Render Shell/one-shot
service, record the evidence heartbeat through
`python /app/scripts/render_entrypoint.py heartbeat --org-id <uuid> --kind ingress --outcome success --detail "INGRESS_VERIFIED <host>"`.
Application-only 413/422
(`platform.request_body_too_large`), loopback, or no rejection exits `2` (NOT
PROVEN); unreachable exits `1`. Static Render Blueprint/Caddy validation in CI
does not replace a live probe; D11 remains OPEN if a future probe does not exit
`0`. The deployed Render endpoint was verified on 2026-12-30 with
`http_status=413 host=pyrb-web.onrender.com loopback=False` and
`INGRESS_VERIFIED`.

## D11 live ingress verification (verified 2026-12-30; re-run after ingress changes)

D11 is **not** closed by middleware tests, Compose config checks, or CI. After
the public HTTPS stack is deployed or its ingress changes, run this exact
command from a machine that can reach the public endpoint (the repository
checkout provides the script):

    python scripts/verify_ingress_limit.py --base-url https://erp.example.com

Replace `erp.example.com` with the real deployed `PYRB_SITE_ADDRESS` (scheme
must be `https`). The script sends a 1 MiB + 1 byte request and requires a
non-loopback HTTPS `413` **without** the application problem code
`platform.request_body_too_large`.

Expected **success** output format (exit code `0`):

    http_status=413 host=erp.example.com loopback=False
    INGRESS_VERIFIED: the deployed ingress rejected the oversized body.
    Record this output, the deployed configuration and the URL to close D11.

**Recorded Render verification (2026-12-30, deployed `c9c37ee`):**

    python scripts/verify_ingress_limit.py --base-url https://pyrb-web.onrender.com
    http_status=413 host=pyrb-web.onrender.com loopback=False
    INGRESS_VERIFIED: the deployed ingress rejected the oversized body.
    Record this output, the deployed configuration and the URL to close D11.
    (exit code 0; Caddy 1 MiB request_body boundary; API private service;
    pyrb-postgres ipAllowList: [])

Failure output formats (do not close D11):

- Exit `2`, application-only rejection:

      http_status=413 host=erp.example.com loopback=False
      NOT_PROVEN: only the APPLICATION middleware rejected the body.
      The ingress limit is unproven. D11 remains OPEN.

  (or HTTP 422 with `platform.request_body_too_large` in the body)

- Exit `2`, loopback origin or no size gate: `NOT_PROVEN: ...` (see script
  output).
- Exit `1`: `ERROR: could not reach ...` (unreachable or bad usage).

Record the exact command, exit code, full stdout/stderr, deployed commit, URL,
and Caddy configuration with the D11 evidence. On Compose, install the optional
`deploy/systemd/pyrb-ingress-verify.*` timer to repeat the probe daily and
record its heartbeat automatically, or record a manual success heartbeat with
`record_ops_heartbeat.py --kind ingress --outcome success --detail "INGRESS_VERIFIED <host>"`.
D11 was verified on 2026-12-30 against the deployed Render frontend
(`http_status=413 host=pyrb-web.onrender.com loopback=False`, `INGRESS_VERIFIED`,
exit 0; API private service; `pyrb-postgres ipAllowList: []`). For a new
deployment or any ingress change, leave D11 stated as OPEN until a fresh probe
exits `0`, and confirm public DNS/ACME issuance, host firewall 80/443
reachability, non-loopback Caddy 413 behavior (without the application problem
code), access log visibility for rejected bodies, and that port 8000 is
unreachable from the public network.
