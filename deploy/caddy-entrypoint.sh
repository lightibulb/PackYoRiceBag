#!/bin/sh
set -eu

# Render web services inject RENDER=true and PYRB_API_UPSTREAM; Compose does not.
if [ -n "${PYRB_API_UPSTREAM:-}" ] || [ "${RENDER:-}" = "true" ]; then
    exec caddy run --config /etc/caddy/render.Caddyfile --adapter caddyfile
fi

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
