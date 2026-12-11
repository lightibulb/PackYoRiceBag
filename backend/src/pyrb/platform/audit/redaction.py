"""Centralized redaction for audit metadata. Applied before persistence.

Redaction is recursive, cannot be bypassed by callers (the recorder always routes
metadata through bound_metadata), and errs toward over-redaction for safety.
"""

from __future__ import annotations

import hashlib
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
        "phone",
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
        "login_identity",
        "email",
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


def identity_digest(login_identity: str) -> str:
    """Stable correlation token for a login identity, without storing it.

    Lets an investigator link repeated attempts against the same identity while
    the raw address stays out of the audit trail. LIMITATION: unsalted SHA-256
    over a low-entropy identifier is dictionary-attackable by anyone holding the
    audit table. This trades strict privacy for correlatability and is recorded,
    not hidden. A salted/HMAC scheme belongs to an approved secret-management
    design, which Phase 1 does not have.
    """
    normalized = login_identity.strip().lower().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()[:16]


# P1R-2 8.7 DECISION (2026-12-10, owner ratification requested):
# identity_digest remains unsalted SHA-256 (truncated) for Phase 1.
# Purpose: correlation, NOT anonymity. Audit read access already requires
# iam:platform.audit.read. Residual risk: dictionary enumeration by anyone
# holding the audit table — ACCEPTED RISK, recorded not hidden.
# Phase-2 prerequisite: HMAC-SHA256 with a versioned key + rotation plan.
# Historical rows keep v0 digest semantics; no migration is performed.
