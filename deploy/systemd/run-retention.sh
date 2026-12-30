#!/bin/sh
# Community/Compose daily retention job: run D1 purge + D10 expiration, then
# record a service heartbeat in the audit trail for the Operations console.
set -u
cd "${PYRB_DIR:-/srv/pyrb}" || exit 1
org_id="${PYRB_ORGANIZATION_ID:?set PYRB_ORGANIZATION_ID in /srv/pyrb/.env}"
older="${PYRB_RETENTION_DAYS:-30}"

record() {
  outcome="$1"
  detail="$2"
  docker compose exec -T app python /app/scripts/record_ops_heartbeat.py \
    --org-id "$org_id" --kind retention --outcome "$outcome" --detail "$detail" \
    >/dev/null 2>&1 || true
}

if docker compose run --rm \
  -e PYRB_BASE_URL -e PYRB_LOGIN -e PYRB_PASSWORD \
  app python /app/scripts/purge_import_payloads.py \
  --org-id "$org_id" --older-than-days "$older"; then
  record success "scheduled retention completed (D1 ${older}d + D10 90d)"
  exit 0
else
  rc=$?
  record failed "scheduled retention failed exit=${rc}"
  exit "$rc"
fi
