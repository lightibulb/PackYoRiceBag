# ADR-012 — Deployment: single VPS Docker Compose

**Status:** Proposed
**Date:** P0.1

## Context
Solo developer, low budget, need real backups, low operational overhead.

## Options considered
Single VPS with Docker Compose; Kubernetes; managed platform (Fly, Railway, Render); bare metal with systemd and no Docker.

## Decision
Single VPS, Docker Compose (Caddy plus app plus worker plus postgres). Nightly encrypted `pg_dump` off-box. CI/CD via GitHub Actions to GHCR plus SSH. Growth path to managed Postgres and horizontal app containers.

## Rationale
- Cheapest viable with acceptable reliability.
- No Kubernetes complexity for a solo dev.
- Docker Compose files are portable and readable.
- Migrations as one-shot containers prevent did-you-migrate incidents.

## Consequences
- Positive: at most about 30 USD per month, single file to deploy, easy to understand.
- Negative: no HA; a VPS outage takes the system down. RTO at most 4 h via restore.
- Neutral: single-instance DB has known trade-offs, accepted at this scale.

## Risks
- Disk fills. Mitigation: alerts at 80 percent disk usage; retention policies; log rotation.
- VPS provider outage. Mitigation: documented snapshot restore procedure on a fresh VPS in at most 4 h.

## Revisit conditions
- When uptime expectations exceed 99.5 percent during business hours, or when multi-branch scale demands, migrate to managed Postgres plus multiple app hosts.
