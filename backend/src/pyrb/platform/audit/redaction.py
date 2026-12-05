"""Centralized redaction for audit metadata. Applied before persistence.

Redaction is recursive, cannot be bypassed by callers (the recorder always routes
metadata through bound_metadata), and errs toward over-redaction for safety.
"""

from __future__ import annotations

import json
from typing import Any

REDACTED: str = "[REDACTED]"
MAX_METADATA_DEPTH: int = 6
MAX_METADATA_BYTES: int = 8192

_SENSITIVE_SUBSTRINGS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "private_key",
        "credential",
        "csrf",
        "session_secret",
    }
)
_SENSITIVE_EXACT = frozenset(
    {
        "authorization",
        "cookie",
        "session_id",
        "pin",
        "otp",
        "key",
    }
)


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    if lowered in _SENSITIVE_EXACT:
        return True
    return any(fragment in lowered for fragment in _SENSITIVE_SUBSTRINGS)


def redact_metadata(value: Any, *, _depth: int = 0) -> Any:
    """Recursively redact sensitive keys. Depth-bounded to prevent abuse."""
    if _depth > MAX_METADATA_DEPTH:
        return "[TRUNCATED_DEPTH]"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if _is_sensitive_key(key_str):
                result[key_str] = REDACTED
            else:
                result[key_str] = redact_metadata(item, _depth=_depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [redact_metadata(item, _depth=_depth + 1) for item in value]
    return value


def bound_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Redact then enforce the serialized-size ceiling.

    redact_metadata returns Any because it recurses over arbitrary values. The
    top-level input is always a dict, so the narrowed result is a dict; the guard
    makes that explicit for the type checker without weakening behavior.
    """
    redacted = redact_metadata(metadata)
    if not isinstance(redacted, dict):
        return {"_truncated": True, "_reason": "redaction_type_unexpected"}
    serialized = json.dumps(redacted, default=str)
    if len(serialized.encode("utf-8")) > MAX_METADATA_BYTES:
        return {"_truncated": True, "_reason": "metadata_exceeded_size_limit"}
    return redacted
