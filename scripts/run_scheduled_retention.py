"""Free scheduled retention runner for the public HTTPS API + heartbeat route.

Intended for GitHub Actions (or any free cron runner) when no paid Render Cron
Job is available. It logs in with a dedicated least-privilege retention
operator, runs D1/D10 retention, and records a retention heartbeat through the
authenticated operation route so `/operations` reflects the actual run.

Credentials, cookies, CSRF tokens, and response bodies are never printed.
Redirects are refused so auth headers cannot leak to another origin.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

MAX_DETAIL = 500


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward authentication material to another origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar), _NoRedirect()
    )


def _post(
    opener: urllib.request.OpenerDirector,
    url: str,
    payload: dict[str, object] | None,
    headers: dict[str, str],
) -> tuple[int, str]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with opener.open(request, timeout=120) as response:
            return int(response.status), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, "connection failure"


def _safe_detail(value: str) -> str:
    return " ".join(value.split())[:MAX_DETAIL]


def _record_heartbeat(
    opener: urllib.request.OpenerDirector,
    *,
    base: str,
    org_id: str,
    csrf: str,
    outcome: str,
    detail: str,
) -> tuple[bool, int]:
    query = urllib.parse.urlencode({"org_id": org_id})
    status, body = _post(
        opener,
        f"{base}/api/v1/operations/heartbeat?{query}",
        {
            "kind": "retention",
            "outcome": outcome,
            "detail": _safe_detail(detail),
        },
        {"x-csrf-token": csrf, "Content-Type": "application/json"},
    )
    if status not in (200, 201):
        return False, status
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        result = {}
    event_id = result.get("event_id")
    if event_id:
        sys.stdout.write(
            f"heartbeat_recorded kind=retention outcome={outcome} event_id={event_id}\n"
        )
    else:
        sys.stdout.write(f"heartbeat_recorded kind=retention outcome={outcome}\n")
    return True, status


def run(
    opener: urllib.request.OpenerDirector,
    *,
    base: str,
    login: str,
    password: str,
    org_id: str,
    older_than_days: int,
    limit: int = 1000,
) -> int:
    base = base.rstrip("/")
    status, body = _post(
        opener,
        f"{base}/api/v1/auth/login",
        {"login_identity": login, "password": password},
        {"Content-Type": "application/json"},
    )
    if status != 200:
        sys.stderr.write(f"retention_failed reason=login http_status={status}\n")
        return 1
    try:
        csrf = json.loads(body).get("csrf_token", "")
    except json.JSONDecodeError:
        csrf = ""
    if not csrf:
        sys.stderr.write("retention_failed reason=login_missing_csrf\n")
        return 1

    query = urllib.parse.urlencode(
        {
            "org_id": org_id,
            "older_than_days": older_than_days,
            "limit": limit,
        }
    )
    status, body = _post(
        opener,
        f"{base}/api/v1/mdm/imports/purge-payloads?{query}",
        None,
        {"x-csrf-token": csrf, "Content-Type": "application/json"},
    )
    if status != 200:
        detail = f"scheduled retention failed: purge http_status={status}"
        ok, heartbeat_status = _record_heartbeat(
            opener,
            base=base,
            org_id=org_id,
            csrf=csrf,
            outcome="failed",
            detail=detail,
        )
        sys.stderr.write(f"retention_failed http_status={status}\n")
        if not ok:
            sys.stderr.write(
                f"heartbeat_failed outcome=failed http_status={heartbeat_status}\n"
            )
        return 1
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        detail = "scheduled retention failed: malformed purge response"
        ok, heartbeat_status = _record_heartbeat(
            opener,
            base=base,
            org_id=org_id,
            csrf=csrf,
            outcome="failed",
            detail=detail,
        )
        if not ok:
            sys.stderr.write(
                f"heartbeat_failed outcome=failed http_status={heartbeat_status}\n"
            )
        sys.stderr.write("retention_failed reason=malformed_response\n")
        return 1

    purged = result.get("purged_count", 0)
    expired = result.get("abandoned_jobs_expired", 0)
    rows_cleared = result.get("abandoned_rows_cleared", 0)
    detail = (
        "scheduled retention completed "
        f"(D1 {older_than_days}d + D10 90d): purged={purged} "
        f"expired={expired} rows_cleared={rows_cleared}"
    )
    sys.stdout.write(
        "retention_ok "
        f"older_than_days={result.get('older_than_days')} "
        f"purged={purged} expired={expired} rows_cleared={rows_cleared}\n"
    )
    ok, heartbeat_status = _record_heartbeat(
        opener,
        base=base,
        org_id=org_id,
        csrf=csrf,
        outcome="success",
        detail=detail,
    )
    if not ok:
        sys.stderr.write(
            f"heartbeat_failed outcome=success http_status={heartbeat_status}\n"
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", required=True)
    parser.add_argument("--older-than-days", type=int, required=True)
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args(argv)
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
    return run(
        build_opener(),
        base=base,
        login=login,
        password=password,
        org_id=args.org_id,
        older_than_days=args.older_than_days,
        limit=args.limit,
    )


if __name__ == "__main__":
    raise SystemExit(main())
