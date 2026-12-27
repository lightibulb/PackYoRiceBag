# Production deployment artifacts (D11)

**Status: deployment artifacts complete; live HTTPS verification pending
deployment. D11 remains OPEN.** No deployed production endpoint has been
verified by the authoring environment. ADR-013's host profile (cloud VPS vs
on-prem mini-PC + UPS) also remains Proposed; this single-host topology is
identical for either profile.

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

- `Dockerfile` — non-root application image using `backend/requirements.lock`.
- `deploy/Dockerfile.caddy` — multi-stage frontend build + Caddy ingress image.
- `.dockerignore` — keeps secrets, tests, and local artifacts out of the image.
- `docker-compose.yml` — single-host stack with fixed Caddy IP and private app.
- `deploy/Caddyfile` — production Caddy config (HTTPS + 1 MiB + SPA serving + API proxy + security headers).
- `deploy/Caddyfile.example` — standalone reverse-proxy template.
- `.env.example` — required Compose secrets/domain placeholders.
- `backend/src/pyrb/worker.py` — minimal worker entrypoint.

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

The worker process does not register a scheduler. Production operations must
install the documented daily off-peak cron (or equivalent scheduler) using the
retention CLI, which is included in the application image:

    15 3 * * * cd /srv/pyrb && docker compose run --rm \
      -e PYRB_BASE_URL=https://<deployed-domain> \
      -e PYRB_LOGIN=<retention-operator> \
      -e PYRB_PASSWORD=<retention-password> \
      app python /app/scripts/purge_import_payloads.py \
      --org-id <organization-uuid> --older-than-days 30

Use a secret-injected environment rather than shell history on shared hosts.
The call applies D1 retryable-row purging and D10 fixed 90-day abandonment
expiration together. Record a successful `purge_ok ...` line daily.

## Monitoring and observability

- Liveness: `GET /healthz` (never touches PostgreSQL).
- Readiness: `GET /readyz` (returns 503 when PostgreSQL is unavailable).
- Logs: structured JSON on stdout/stderr for `app` and `worker`; collect them
  with the host log stack and configure retention/rotation.
- PostgreSQL: Compose preloads `pg_stat_statements` and the first-time init
  script creates the extension. Verify with `SHOW shared_preload_libraries;`,
  `SHOW compute_query_id;`, and `SELECT count(*) FROM pg_stat_statements;`
  (see `docs/architecture/P0.F1/07-pg-stat-statements-provisioning.md`).
- External uptime/error alerting is an infrastructure-owner prerequisite
  (ADR-016): configure alerts on `/healthz`, `/readyz`, HTTP 5xx logs, disk
  space, PostgreSQL availability, and missed nightly backups. No Prometheus
  stack is bundled in this repository; do not claim production observability
  until the external monitor and alert routing are verified.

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

## D11 live ingress verification (operator must run)

D11 is **not** closed by middleware tests, Compose config checks, or CI. After
the public HTTPS stack is deployed, run this exact command from a machine that
can reach the public endpoint (the repository checkout provides the script):

    python scripts/verify_ingress_limit.py --base-url https://erp.example.com

Replace `erp.example.com` with the real deployed `PYRB_SITE_ADDRESS` (scheme
must be `https`). The script sends a 1 MiB + 1 byte request and requires a
non-loopback HTTPS `413` **without** the application problem code
`platform.request_body_too_large`.

Expected **success** output format (exit code `0`):

    http_status=413 host=erp.example.com loopback=False
    INGRESS_VERIFIED: the deployed ingress rejected the oversized body.
    Record this output, the deployed configuration and the URL to close D11.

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
and Caddy configuration with the D11 evidence. Until that operator run exits
`0`, leave D11 stated as **OPEN — deployment artifacts complete; live HTTPS
verification pending deployment**. The deployment/infrastructure owner must
also confirm public DNS/ACME issuance, host firewall 80/443 reachability,
non-loopback Caddy 413 behavior (without the application problem code), access
log visibility for rejected bodies, and that port 8000 is unreachable from the
public network.
