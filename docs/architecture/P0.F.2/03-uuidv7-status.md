# P0.F.2 UUIDv7 Status (T-01)

ADR-P0F1-001 remains PROPOSED. Dependency verification is NOT complete.
Python 3.12 preserved (ADR-002 Accepted). No stdlib uuid7() in 3.12.

Required evidence before Acceptance:
1. uuid6 (or chosen lib) declares and tests Python 3.12 support.
2. License confirmed (MIT/Apache) and compatible.
3. RFC 9562 UUIDv7 compliance confirmed.
4. Monotonicity guarantee documented (clock + counter behavior).
5. Thread/process safety documented.
6. Pure-Python fallback works in Termux (no mandatory C extension).
7. pip-audit clean at pinned version.
8. Exact version pinned in requirements.lock; only platform/ids.py imports it.
9. Fallback Option C (project-owned generator) design reviewed if A fails.

Until all nine are evidenced, status stays Proposed. Do not mark Accepted.
