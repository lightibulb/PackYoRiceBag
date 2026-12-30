#!/bin/sh
# Community/Compose D11 live HTTPS ingress probe with audit heartbeat.
set -u
cd "${PYRB_DIR:-/srv/pyrb}" || exit 1
org_id="${PYRB_ORGANIZATION_ID:?set PYRB_ORGANIZATION_ID in /srv/pyrb/.env}"
base_url="${PYRB_BASE_URL:-https://${PYRB_SITE_ADDRESS:?set PYRB_SITE_ADDRESS or PYRB_BASE_URL}}"

record() {
  docker compose exec -T app python /app/scripts/record_ops_heartbeat.py \
    --org-id "$org_id" --kind ingress --outcome "$1" --detail "$2" \
    >/dev/null 2>&1 || true
}

output=$(python3 scripts/verify_ingress_limit.py --base-url "$base_url" 2>&1)
rc=$?
summary=$(printf '%s\n' "$output" | grep -m1 -E 'http_status=|ERROR:|NOT_PROVEN|INGRESS_VERIFIED' || true)
if [ "$rc" -eq 0 ]; then
  record success "INGRESS_VERIFIED ${summary}"
  printf '%s\n' "$output"
  exit 0
else
  record failed "exit=${rc} ${summary}"
  printf '%s\n' "$output" >&2
  exit "$rc"
fi
