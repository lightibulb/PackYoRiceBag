# Backup and Recovery Runbook

This runbook implements the backup/recovery policy in
`docs/architecture/P0.3/15-backup-recovery.md` and the deployment topology in
`docs/guides/deployment.md`. It is a procedural artifact; **production restore
drill evidence is still required** before Phase 3 production acceptance.

## Targets and scope

- Initial RPO: **<= 24 h** via nightly full logical dump.
- Initial RTO: **<= 4 h** on a rebuilt single host.
- Backup scope: PostgreSQL database (`pg_dump` custom format) and persistent
  application file volumes if/when file-backed imports are introduced. Current
  P3 deployment stores import payloads in PostgreSQL.
- Retention recommendation: **14 daily / 8 weekly / 12 monthly** encrypted
  offsite copies; keep encryption keys separate from backups.
- A backup is not verified until a scratch-instance restore has been performed
  and the invariant checks below pass.

## Prerequisites

1. Docker Compose stack from `docker-compose.yml` running on the host.
2. `.env` with `POSTGRES_DB`, `POSTGRES_OWNER_USER`, and
   `POSTGRES_OWNER_PASSWORD` set; never pass the password on the command line.
3. An encryption tool (`age` or `gpg`) and offsite storage client (`rclone`)
   provisioned by the infrastructure owner with separate credentials.
4. Backup directory `/srv/pyrb-backups` owned by the operator account with mode
   `0700`.

## Backup procedure

### Automated host timer (recommended)

The repository ships `deploy/systemd/run-backup.sh` and the matching
`pyrb-backup.service`/`.timer` templates. It performs the same encrypted dump,
checksum, offsite copy, and records a backup heartbeat visible on the
`/operations` console:

    # .env (chmod 600) supplies PYRB_ORGANIZATION_ID, BACKUP_AGE_RECIPIENT,
    # BACKUP_RCLONE_REMOTE, and optionally BACKUP_DIR
    sudo cp deploy/systemd/pyrb-backup.service /etc/systemd/system/
    sudo cp deploy/systemd/pyrb-backup.timer /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now pyrb-backup.timer
    systemctl list-timers pyrb-backup.timer
    journalctl -u pyrb-backup.service

The script records success/failure through `scripts/record_ops_heartbeat.py`
using the app container and least-privilege database connection. Do not paste
backup, encryption, or database secrets into the command line or UI.

### Manual procedure

Run nightly off-peak (for example 02:15 host time). The example uses `age`;
substitute the organization-approved encryption recipient and offsite remote.

```sh
set -eu
cd /srv/pyrb
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_dir=/srv/pyrb-backups
mkdir -p "$backup_dir"
docker compose exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "$backup_dir/pyrb-$stamp.dump"
sha256sum "$backup_dir/pyrb-$stamp.dump" > "$backup_dir/pyrb-$stamp.dump.sha256"
age -r "$BACKUP_AGE_RECIPIENT" \
  -o "$backup_dir/pyrb-$stamp.dump.age" "$backup_dir/pyrb-$stamp.dump"
rclone copy "$backup_dir/pyrb-$stamp.dump.age" "$BACKUP_RCLONE_REMOTE:pyrb/"
rm -f "$backup_dir/pyrb-$stamp.dump"
```

Record the timestamp, exit status, file size, checksum, and offsite upload
result in the operator log. Configure an external monitor/alert on missed nightly
backups.

## Restore procedure

Restore only with writes stopped. Use a scratch database first for drills and
verification.

### Restore to scratch (mandatory quarterly drill)

```sh
set -eu
cd /srv/pyrb
backup=/srv/pyrb-backups/pyrb-<timestamp>.dump.age
age -d -i "$BACKUP_AGE_IDENTITY" "$backup" > /tmp/pyrb-restore.dump
docker compose exec -T postgres sh -c \
  'dropdb -U "$POSTGRES_USER" --if-exists pyrb_restore_check &&
   createdb -U "$POSTGRES_USER" pyrb_restore_check'
docker compose exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d pyrb_restore_check --clean --if-exists --no-owner' \
  < /tmp/pyrb-restore.dump
docker compose exec -T postgres psql -U "$POSTGRES_USER" -d pyrb_restore_check \
  -c 'SELECT version_num FROM public.alembic_version;'
docker compose exec -T postgres psql -U "$POSTGRES_USER" -d pyrb_restore_check \
  -c 'SELECT count(*) FROM org.organization; SELECT count(*) FROM procurement.reconciliation;'
rm -f /tmp/pyrb-restore.dump
```

Expected: `alembic_version` equals the deployed migration head, row counts are
non-zero for business data, and the restored database passes the application
smoke checks (`/readyz`, reconciliation summary read, inventory balance check).
Drop `pyrb_restore_check` after recording evidence. After a successful drill,
record the operator heartbeat so the Operations console reflects the rehearsal:

    docker compose exec -T app python /app/scripts/record_ops_heartbeat.py \
      --org-id <organization-uuid> --kind restore_drill --outcome success \
      --detail "scratch restore YYYY-MM-DD; RTO measured; smoke checks passed"

For Render, use the Render Shell/one-shot service equivalent:
`python /app/scripts/render_entrypoint.py heartbeat --org-id <organization-uuid> --kind restore_drill --outcome success --detail "..."`.
A failed drill should be recorded with `--outcome failed`; the Operations
console then shows a failed state rather than stale/absent evidence.

### Restore production host (after corruption/irreversible failure)

1. Stop writes: `docker compose stop app worker caddy`.
2. Preserve evidence: snapshot the failed PostgreSQL data directory/volume and
   logs; do not overwrite the only copy.
3. Restore the latest verified encrypted dump into a fresh PostgreSQL volume or
   rebuilt host using the same Compose topology and pinned PostgreSQL 17 image.
4. Run `docker compose run --rm migrate` only if the dump is older than the
   deployed migration head; otherwise verify `alembic_version` and start
   `app`, `worker`, `caddy`.
5. Verify `/healthz` and `/readyz`, run smoke queries, and reopen traffic only
   after the invariant checks pass.
6. Record incident time, chosen backup timestamp, restore duration (RTO), data
   loss window (RPO), and verification results; record a restore-drill heartbeat
   only when it is an actual rehearsal, not an incident recovery.

## Failed migration recovery

- Migrations are transactional in PostgreSQL; a failed DDL transaction rolls
  back. Do not leave the app running against a partially migrated database.
- **Always take a fresh encrypted backup before applying a migration in
  production.**
- If a migration fails, keep the app stopped, capture the migration/error log,
  and restore the verified pre-migration backup (or a verified PITR backup if
  configured) before retrying.
- Non-transactional operations (for example future `CREATE INDEX CONCURRENTLY`)
  require their own documented cleanup plan before production use.
- Historical downgrades are not a production rollback strategy. Populated
  downgrades may fail on expired jobs, issued document sequences, seeded
  permission references, or duplicate gate receipts. Recover by restoring the
  verified backup and deploying the prior application image.

## Render deployment target (additional)

The Render Blueprint (`render.yaml`, see `docs/guides/deployment.md`) is an
additional target and uses the same `pg_dump`/`pg_restore` policy above.
Render Postgres has `ipAllowList: []` (no public connections), so logical
dumps/restores must run through Render's managed backup/logical export
facility or from a same-region Render service on the private network; do not
open public database access for ad hoc dumps. Paid Render Postgres provides
managed backups/PITR/logical exports, while the free plan expires after 30
days without backups; confirm the workspace plan and retention in Render and
record backups offsite with the same encryption/checksum/monitoring controls.
Render's pre-deploy migration (`scripts/render_entrypoint.py migrate`) does
not replace taking a verified pre-migration backup. Managed backups do not
satisfy the restore drill requirement: **Current rehearsal status remains NOT
YET REHEARSED** until a scratch restore is performed and recorded.

### Free Render restore-drill path (no second paid Render database)

If the current Render PostgreSQL plan exposes a logical export/download, run
the quarterly drill locally at no extra platform cost:

1. Export/download a logical dump from the Render dashboard (or use a verified
   Render-managed backup export) and keep it encrypted/access-controlled.
2. Start a disposable local PostgreSQL 17 container (or owned local server),
   never a public database:
   `docker run --rm --name pyrb-restore -e POSTGRES_PASSWORD=... -p 127.0.0.1:55432:5432 postgres:17`
3. Restore the dump with `pg_restore --clean --if-exists --no-owner` (or
   `psql` for a plain SQL export) into the scratch database.
4. Verify `public.alembic_version`, organization/procurement/inventory row
   counts, and application smoke checks; measure elapsed restore time (RTO)
   and data-loss window (RPO).
5. Drop the local scratch container/database and retain timestamps, dump
   checksum, row-count output, and measured RTO/RPO in the operator log.
6. Record the heartbeat from a one-shot Render Shell session:
   `python /app/scripts/render_entrypoint.py heartbeat --org-id <org-uuid> --kind restore_drill --outcome success --detail "local scratch restore YYYY-MM-DD; RTO measured; checks passed"`.

If the current Render plan does **not** expose any backup/logical export, there
is no honest $0 path to a production restore drill: either enable the provider's
backup/export capability or move the database to a host you control where
`pg_dump`/`pg_restore` are free. Do not restore production data into random
free third-party databases or commit dumps to the repository. Neon free (if
adopted later) can be used with a free local `pg_dump`/scratch branch, subject
to its current plan restore-window limits; the Neon cutover is intentionally
deferred until separately approved.

## Preflight checks for populated upgrades

Before upgrading a populated pre-Phase-3 database to current head, run these
read-only checks and resolve any rows safely:

```sql
-- P3.4 0042 preflight: active receipts must be unique per gate entry.
SELECT organization_id, gate_entry_id, count(*)
FROM procurement.purchase_receipt
WHERE status IN ('draft','posted')
GROUP BY organization_id, gate_entry_id
HAVING count(*) > 1;

-- P3.5 0048 preflight: unsupported currency_mismatch category rows.
SELECT id, calculation_id, discrepancy_key
FROM procurement.reconciliation_discrepancy
WHERE discrepancy_type = 'currency_mismatch';
```

Resolve duplicates by cancelling/reversing the superseded draft/receipt through
normal application workflows where possible; do not delete financial history.
For an unexpected `currency_mismatch` row, stop and escalate to the owner (the
application never generated this category); retain the row for evidence and
record the approved remediation before upgrading.

## Verification evidence to record

| Field | Required evidence |
|---|---|
| Backup timestamp / size / SHA-256 | Operator log + checksum file |
| Encryption / offsite upload | `age`/`rclone` exit status (no secrets logged) |
| Restore drill date / operator | Scratch restore log and elapsed time |
| Migration head / row counts | `alembic_version` and query output |
| Smoke checks | `/healthz`, `/readyz`, API read-only smoke results |
| RPO / RTO measured | Actual recovery point and elapsed restore time |

**Current rehearsal status: NOT YET REHEARSED.** The infrastructure/operations
owner must perform a restore drill and retain the output/evidence before Phase
3 production acceptance. The Operations console only displays a recorded
heartbeat; it does not create drill evidence on its own, so do not claim
verified recovery capability until the evidence is attached.
