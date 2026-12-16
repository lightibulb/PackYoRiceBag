"""Operator probe: PROVE the deployed request-body limit rejects oversized input.

P2R-25 / F6. The application middleware bounds buffering at 1 MiB, but a hard
ingress limit is the outer defence and is NOT optional. Until this probe passes
against the deployed URL, production body-size protection is UNVERIFIED.

Accepted rejections:
    413 -> the ingress/proxy rejected it (preferred outer defence)
    422 with code platform.request_body_too_large -> the application middleware

Any other status (notably 401/403/201) means the body reached the route, i.e.
the size gate did NOT fire.

Usage:
    python scripts/verify_ingress_limit.py --base-url https://erp.example.com
"""
from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request

MAX_BYTES = 1_048_576
PATH = "/api/v1/mdm/imports?org_id=00000000-0000-7000-8000-000000000000&entity_type=unit"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if not base.startswith("https://") and "127.0.0.1" not in base:
        sys.stderr.write("ABORT: use https (localhost excepted for development).\n")
        return 1

    request = urllib.request.Request(
        base + PATH,
        data=b"x" * (MAX_BYTES + 1),
        headers={"Content-Type": "text/csv"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            status, body = response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read().decode("utf-8", "replace")
    except urllib.error.URLError as exc:
        sys.stderr.write(f"ABORT: could not reach {base}: {exc}\n")
        return 1

    sys.stdout.write(f"HTTP {status}\n")
    if status == 413:
        sys.stdout.write("PASS: ingress rejected the oversized body (outer defence).\n")
        return 0
    if status == 422 and "platform.request_body_too_large" in body:
        sys.stdout.write(
            "PASS (application layer only): the middleware rejected the body.\n"
            "The ingress limit is still unproven -- configure it and re-run.\n"
        )
        return 0
    sys.stdout.write("FAIL: the oversized body was NOT rejected by a size gate.\n")
    sys.stdout.write(body[:400] + "\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
