"""Probe whether the DEPLOYED INGRESS enforces a request-body limit.

D11 semantics — the exit code is the claim:
    0  INGRESS VERIFIED   413 from a non-loopback https origin, without app problem code
    2  NOT PROVEN         413/422 with platform.request_body_too_large (app middleware),
                          or 413 from loopback, or no rejection
    1  ERROR              unreachable / bad usage

Application middleware returns HTTP 413 with the RFC 9457 problem code
platform.request_body_too_large. That body is NOT ingress evidence: the ingress
may not have a body limit at all. A 413 from a local development process is not
production evidence either. Only a 413 obtained from the actual deployed https
endpoint WITHOUT the application problem code counts for D11.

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
PATH = (
    "/api/v1/mdm/imports?org_id=00000000-0000-7000-8000-000000000000&entity_type=unit"
)
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})
APP_BODY_CODE = "platform.request_body_too_large"


def classify_response(
    *, status: int, body: str, host: str, scheme: str
) -> tuple[int, str]:
    """Return (exit_code, diagnostic) for one probe response."""
    local = host in _LOOPBACK
    if status in {413, 422} and APP_BODY_CODE in body:
        return 2, (
            "NOT_PROVEN: only the APPLICATION middleware rejected the body.\n"
            "The ingress limit is unproven. D11 remains OPEN.\n"
        )
    if status == 413 and not local and scheme == "https":
        return 0, (
            "INGRESS_VERIFIED: the deployed ingress rejected the oversized body.\n"
            "Record this output, the deployed configuration and the URL to close D11.\n"
        )
    if status == 413 and local:
        return 2, (
            "NOT_PROVEN: 413 came from a LOOPBACK origin. That is a local process,\n"
            "not the production ingress. D11 remains OPEN.\n"
        )
    return 2, (
        "NOT_PROVEN: no size gate rejected the request. D11 remains OPEN.\n"
        + body[:400]
        + "\n"
    )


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
        with urllib.request.urlopen(request, timeout=60) as response:
            status, body = response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read().decode("utf-8", "replace")
    except urllib.error.URLError as exc:
        sys.stderr.write(f"ERROR: could not reach {base}: {exc}\n")
        return 1

    sys.stdout.write(f"http_status={status} host={host} loopback={local}\n")
    code, diagnostic = classify_response(
        status=status, body=body, host=host, scheme=parsed.scheme
    )
    sys.stdout.write(diagnostic)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
