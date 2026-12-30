#!/bin/sh
# Community/Compose nightly encrypted PostgreSQL backup with offsite copy and
# an audit heartbeat (fingerprint-only detail; no secrets or plaintext kept).
set -u
cd "${PYRB_DIR:-/srv/pyrb}" || exit 1
org_id="${PYRB_ORGANIZATION_ID:?set PYRB_ORGANIZATION_ID in /srv/pyrb/.env}"
backup_dir="${BACKUP_DIR:-/srv/pyrb-backups}"
: "${BACKUP_AGE_RECIPIENT:?set BACKUP_AGE_RECIPIENT in /srv/pyrb/.env}"
: "${BACKUP_RCLONE_REMOTE:?set BACKUP_RCLONE_REMOTE in /srv/pyrb/.env}"

record() {
  docker compose exec -T app python /app/scripts/record_ops_heartbeat.py \
    --org-id "$org_id" --kind backup --outcome "$1" --detail "$2" \
    >/dev/null 2>&1 || true
}

fail() {
  record failed "$1"
  printf '%s\n' "backup_failed: $1" >&2
  exit 1
}

umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$backup_dir" || fail "cannot create backup directory"
dump="$backup_dir/pyrb-$stamp.dump"
sealed="$backup_dir/pyrb-$stamp.dump.age"
sha="$backup_dir/pyrb-$stamp.dump.sha256"

docker compose exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "$dump" || { rm -f "$dump"; fail "pg_dump failed"; }
sha256sum "$dump" > "$sha" || { rm -f "$dump" "$sha"; fail "checksum failed"; }
age -r "$BACKUP_AGE_RECIPIENT" -o "$sealed" "$dump" \
  || { rm -f "$dump" "$sealed"; fail "encryption failed"; }
rclone copy "$sealed" "${BACKUP_RCLONE_REMOTE%/}/" \
  || { rm -f "$dump" "$sealed"; fail "offsite upload failed"; }
rm -f "$dump"
record success "nightly backup $stamp encrypted, checksummed, and copied offsite"
exit 0
