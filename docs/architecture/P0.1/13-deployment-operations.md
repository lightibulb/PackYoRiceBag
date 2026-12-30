# D13. Deployment, Operations, Reporting & Background Processing

## Initial deployment (ADR-013 — Proposed pending field validation)

**Deployment status: DEPLOYMENT ARTIFACTS COMPLETE; D11 LIVE INGRESS VERIFIED
(2026-12-30).** The repository contains `Dockerfile`, `.dockerignore`,
`docker-compose.yml`, `.env.example`, `deploy/Caddyfile` (plus the standalone
`deploy/Caddyfile.example`), `backend/src/pyrb/worker.py`, and
`docs/guides/deployment.md`; the Render Blueprint target is in `render.yaml`
with `pyrb-web` public at `https://pyrb-web.onrender.com` and `pyrb-api`/
`pyrb-worker` private. The single-host compose topology is `caddy` + `app` +
`worker` + `postgres` with Caddy as the only published ingress and a private app
port; `worker.py` is a minimal lifecycle/connectivity entrypoint (no job queue or
scheduler yet). ADR-013 remains Proposed pending host-profile validation (VPS vs
on-prem mini-PC + UPS). D11 live ingress verification passed on 2026-12-30:
`python scripts/verify_ingress_limit.py --base-url https://pyrb-web.onrender.com`
exited 0 with `http_status=413 host=pyrb-web.onrender.com loopback=False` and
`INGRESS_VERIFIED`; re-run after ingress changes. Render API provisioning
remediation and deployment evidence are recorded in `REMEDIATION.md`.
- **Profile C (cloud VPS)**: ~€4–8/month class provider [A-estimate]. Pros: uptime, remote access,
  no mill hardware. Cons: mill operations depend on internet — weighbridge entry stalls on outage.
- **Profile L (on-prem mini-PC at mill)**: one-time hardware + UPS for load-shedding; LAN keeps
  mill operating during internet outages; remote access via Tailscale (free tier). Cons: physical
  security, power, local backup discipline.
DECISION GATE [O]: measured mill internet uptime + power survey decides profile. The compose file
and architecture are IDENTICAL for both — this is why the choice is deferred safely.

## Environments
- **Dev (Termux-native)**: pkg python, postgresql (local cluster via pg_ctl), nodejs-lts; tmux for
  app+worker; no Docker available in Termux [V-constraint]. Tests run against local PG.
- **CI (GitHub Actions)**: lint (ruff), types (mypy/pyright), import-linter, pytest vs PG service
  container, concurrency proof suite, frontend build + Vitest, OpenAPI client drift check,
  Alembic upgrade dry-run on empty DB.
- **Prod**: compose on chosen host; deploy over SSH from CI on tagged release; migrations run
  BEFORE app swap, expand-contract only, backup immediately before migrate; destructive changes
  require explicit ADR. Rollback = previous image + forward-compatible schema.

## Backups and recovery
Nightly `pg_dump` (custom format) + file-volume tar → encrypt (age) → offsite (rclone to cheap
object storage) [A: target cost ~$1–2/mo]. Retention: 14 daily / 8 weekly / 12 monthly [A].
Phase 2: WAL archiving for ≤15 min RPO. Quarterly RESTORE DRILL on a scratch instance is mandatory
— an untested backup is not a backup. Restore runbook lives in ops docs (later phase).

## Observability
Structured JSON logs with correlation ids; `/healthz` (liveness) + `/readyz` (DB check); error
tracking (Sentry free tier or equivalent) [A]; external uptime check; `pg_stat_statements` enabled;
slow-query log threshold 500 ms [A]. No Prometheus stack initially — revisit at measured need.

## Reporting strategy (R12) [R]
| Report class | Source | Isolation mechanism |
|---|---|---|
| Operational dashboards (stock on hand, today's tickets, WIP) | balance/subledger indexed reads | cheap queries, no special isolation |
| Stock / yield / production reports | read views over ledger + genealogy | reporting DB role with `statement_timeout` (e.g., 30 s [A]) |
| Valuation, trial balance, P&L, balance sheet, cash flow | journal-line aggregate views; materialized views for heavy period reports | `REFRESH MATERIALIZED VIEW CONCURRENTLY` (requires unique index [V]) run by worker off-peak |
| Tax reports | tax module records, configurable formats | on-demand export jobs |
| Ad-hoc analytics | later: streaming read replica | growth path only, NOT initial |
Reporting role is read-only at DB privilege level; it cannot write operational tables even if code
is wrong. Long reports run as jobs producing downloadable artifacts, never inside request cycles.

## Background job inventory [R]
Outbox dispatcher (poll ~1 s); notification dispatch; PDF/CSV export; materialized view refresh;
nightly three-way reconciliation; reservation expiry release; in-transit aging; retention jobs;
backup verification ping. Scheduler = table-driven loop inside worker (no APScheduler dependency
needed initially). Singleton jobs guarded by advisory locks. NO broker/Redis: single host, low job
rate [A], PG queue suffices; revisit thresholds in ADR-012.

## Growth path (no rewrite)
1. Bigger host / more uvicorn workers (stateless app; sessions in PG).
2. Move worker to its own host (same image).
3. PG streaming read replica for reporting.
4. Partition movement/journal ledgers by year.
5. Extract a module into a service ONLY with measured scaling evidence + new ADR (outbox already
   provides the event seam).
