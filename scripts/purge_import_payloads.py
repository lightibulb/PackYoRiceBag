"""Operator CLI: invoke the authenticated payload-retention endpoint.

P2R-25. Uses ONLY the standard library and the REAL API, so authorization,
tenant scoping and audit are the production path -- not a bypass.

The retention window is REQUIRED. No default exists here or in the application:
the period is a business decision (P0.1 rule 26). docs/project/PHASE2-DECISIONS.md
records a PROVISIONAL recommendation for the owner to ratify.

Credentials are read from the environment and never printed.

Usage:
    PYRB_BASE_URL=https://erp.example.com \
    PYRB_LOGIN=admin@example.com PYRB_PASSWORD=... \
    python scripts/purge_import_payloads.py --org-id UUID --older-than-days 30

Scheduling: invoke from cron/systemd-timer at the ratified cadence. No queue,
broker or worker is introduced.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def _post(url: str, payload: dict[str, str] | None, headers: dict[str, str]) -> tuple[int, str]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", required=True)
    parser.add_argument("--older-than-days", type=int, required=True)
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args()
    if args.older_than_days < 1:
        sys.stderr.write("ABORT: --older-than-days must be >= 1.\n")
        return 1

    base = os.environ.get("PYRB_BASE_URL", "").rstrip("/")
    login = os.environ.get("PYRB_LOGIN", "")
    password = os.environ.get("PYRB_PASSWORD", "")
    if not base or not login or not password:
        sys.stderr.write("ABORT: set PYRB_BASE_URL, PYRB_LOGIN, PYRB_PASSWORD.\n")
        return 1
    if not base.startswith("https://") and "127.0.0.1" not in base:
        sys.stderr.write("ABORT: use https (localhost excepted for development).\n")
        return 1

    status, body = _post(
        f"{base}/api/v1/auth/login",
        {"login_identity": login, "password": password},
        {"Content-Type": "application/json"},
    )
    if status != 200:
        sys.stderr.write(f"ABORT: login failed with HTTP {status}.\n")
        return 1
    parsed = json.loads(body)
    csrf = parsed.get("csrf_token", "")
    cookie = parsed.get("session_cookie", "")
    headers = {"x-csrf-token": csrf, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie

    query = (
        f"org_id={args.org_id}&older_than_days={args.older_than_days}&limit={args.limit}"
    )
    status, body = _post(
        f"{base}/api/v1/mdm/imports/purge-payloads?{query}", None, headers
    )
    sys.stdout.write(f"HTTP {status}\n{body}\n")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
