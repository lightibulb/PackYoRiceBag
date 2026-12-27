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
- `caddy`: the sole host-published service (80/443 TCP and 443 UDP). It obtains
  the HTTPS certificate automatically for `PYRB_SITE_ADDRESS`, enforces the
  1 MiB outer body limit, and proxies to `app:8000` over the private network.

Artifacts:

- `Dockerfile` — non-root application image using `backend/requirements.lock`.
- `.dockerignore` — keeps secrets, tests, and local artifacts out of the image.
- `docker-compose.yml` — single-host stack with fixed Caddy IP and private app.
- `deploy/Caddyfile` — production Caddy config (HTTPS + 1 MiB + security headers).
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

    git pull
    docker compose build
    docker compose run --rm migrate
    docker compose up -d app worker caddy

The `migrate` command is idempotent for migrations and role provisioning. Keep
the `.env` secrets stable across upgrades; rotating them requires re-running the
migrate service so the role passwords match the app connection URL.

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
verification pending deployment**.
