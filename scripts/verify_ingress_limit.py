"""Probe whether the DEPLOYED INGRESS enforces a request-body limit.

D11 semantics — the exit code is the claim:
    0  INGRESS VERIFIED   413 from a non-loopback https origin
    2  NOT PROVEN         422 app middleware, or 413 from loopback, or no rejection
    1  ERROR              unreachable / bad usage

A 422 from application middleware is NOT ingress evidence. A 413 from a local
development process is NOT production evidence. Neither may be reported as
closing D11. Only a 413 obtained from the actual deployed https endpoint counts.

Usage:
    python scripts/verify_ingress_limit.py --base-url https://erp.example.com
"""
from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES = 1_048_576
PATH = "/api/v1/mdm/imports?org_id=00000000-0000-7000-8000-000000000000&entity_type=unit"
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    parsed = urllib.parse.urlparse(base)
    host = parsed.hostname or ""
    local = host in _LOOPBACK
    if parsed.scheme != "https" and not local:
        sys.stderr.write("ABORT: use https for a deployed endpoint.\n")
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
        sys.stderr.write(f"ERROR: could not reach {base}: {exc}\n")
        return 1

    sys.stdout.write(f"http_status={status} host={host} loopback={local}\n")
    if status == 413 and not local and parsed.scheme == "https":
        sys.stdout.write(
            "INGRESS_VERIFIED: the deployed ingress rejected the oversized body.\n"
            "Record this output, the deployed configuration and the URL to close D11.\n"
        )
        return 0
    if status == 413 and local:
        sys.stdout.write(
            "NOT_PROVEN: 413 came from a LOOPBACK origin. That is a local process,\n"
            "not the production ingress. D11 remains OPEN.\n"
        )
        return 2
    if status == 422 and "platform.request_body_too_large" in body:
        sys.stdout.write(
            "NOT_PROVEN: only the APPLICATION middleware rejected the body.\n"
            "The ingress limit is unproven. D11 remains OPEN.\n"
        )
        return 2
    sys.stdout.write(
        "NOT_PROVEN: no size gate rejected the request. D11 remains OPEN.\n"
    )
    sys.stdout.write(body[:400] + "\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
