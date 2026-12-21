"""Operator CLI: invoke the authenticated payload-retention endpoint.

P2RES §6. The login response body carries csrf_token / user_id / display_name
and the HttpOnly session cookie arrives in Set-Cookie (never in the body). The
previous version read a nonexistent body field and discarded response headers,
so the protected call could not authenticate.

This version uses http.cookiejar.CookieJar with HTTPCookieProcessor, so the real
Set-Cookie is captured and replayed automatically to the SAME origin. Redirects
are REFUSED: following one would forward the x-csrf-token header to another
origin. Credentials, cookies and tokens are never printed.

The D1 retryable-row retention window is REQUIRED. No default exists here or in
the application: the period is an owner decision. The same daily run also
applies the owner-approved fixed 90-day D10 abandonment window to uploaded and
preview_ready import jobs; expired jobs keep their job/row/audit history while
payload bytes are removed. See docs/project/PHASE2-DECISIONS.md.

Usage:
    PYRB_BASE_URL=https://erp.example.com PYRB_LOGIN=... PYRB_PASSWORD=... \\
      python scripts/purge_import_payloads.py --org-id UUID --older-than-days 30
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward authentication material to another origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def build_opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar), _NoRedirect()
    )


def _post(
    opener: urllib.request.OpenerDirector,
    url: str,
    payload: dict[str, str] | None,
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

    opener = build_opener()
    status, body = _post(
        opener,
        f"{base}/api/v1/auth/login",
        {"login_identity": login, "password": password},
        {"Content-Type": "application/json"},
    )
    if status != 200:
        sys.stderr.write(f"ABORT: login failed with HTTP {status}.\n")
        return 1
    try:
        csrf = json.loads(body).get("csrf_token", "")
    except json.JSONDecodeError:
        sys.stderr.write("ABORT: malformed login response.\n")
        return 1
    if not csrf:
        sys.stderr.write("ABORT: login response carried no CSRF token.\n")
        return 1

    query = (
        f"org_id={args.org_id}&older_than_days={args.older_than_days}&limit={args.limit}"
    )
    status, body = _post(
        opener,
        f"{base}/api/v1/mdm/imports/purge-payloads?{query}",
        None,
        {"x-csrf-token": csrf, "Content-Type": "application/json"},
    )
    if status != 200:
        sys.stderr.write(f"purge_failed http_status={status}\n")
        sys.stderr.write(body[:400] + "\n")
        return 1
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        sys.stderr.write("purge_failed reason=malformed_response\n")
        return 1
    # Structured, secret-free operational line. Counters only; never payloads.
    sys.stdout.write(
        "purge_ok"
        f" older_than_days={result.get('older_than_days')}"
        f" abandonment_window_days={result.get('abandonment_window_days')}"
        f" purged={result.get('purged_count')}"
        f" jobs_examined={result.get('jobs_examined')}"
        f" jobs_skipped={result.get('jobs_skipped')}"
        f" jobs_affected={result.get('jobs_affected')}"
        f" abandoned_jobs_examined={result.get('abandoned_jobs_examined')}"
        f" abandoned_jobs_skipped={result.get('abandoned_jobs_skipped')}"
        f" abandoned_jobs_expired={result.get('abandoned_jobs_expired')}"
        f" abandoned_rows_cleared={result.get('abandoned_rows_cleared')}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
