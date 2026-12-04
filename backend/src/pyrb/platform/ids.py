"""Platform UUIDv7 generator (ADR-018).

Uses the stdlib generator on Python 3.14+, otherwise a project-owned RFC 9562
version-7 fallback. No third-party uuid6 dependency: the nine verification items
in P0.F.2/03 remain unmet. Only this module may generate identifiers.
"""

from __future__ import annotations

import os
import sys
import time
import uuid


def _generate_uuidv7_fallback() -> uuid.UUID:
    """RFC 9562 version 7: 48-bit ms timestamp, version nibble 7, variant 10, random payload."""
    timestamp_ms = int(time.time() * 1000)
    rand_bytes = os.urandom(10)

    b = bytearray(16)
    b[0] = (timestamp_ms >> 40) & 0xFF
    b[1] = (timestamp_ms >> 32) & 0xFF
    b[2] = (timestamp_ms >> 24) & 0xFF
    b[3] = (timestamp_ms >> 16) & 0xFF
    b[4] = (timestamp_ms >> 8) & 0xFF
    b[5] = timestamp_ms & 0xFF

    b[6] = 0x70 | (rand_bytes[0] & 0x0F)
    b[7] = rand_bytes[1]
    b[8] = 0x80 | (rand_bytes[2] & 0x3F)
    for i in range(3, 10):
        b[6 + i] = rand_bytes[i]

    return uuid.UUID(bytes=bytes(b))


def uuid7() -> uuid.UUID:
    """Return an RFC 9562 version-7 UUID.

    The version gate is explicit so the type checker resolves the native branch
    only on interpreters whose typeshed declares uuid7, avoiding an Any return.
    """
    if sys.version_info >= (3, 14):
        native: uuid.UUID = uuid.uuid7()
        return native
    return _generate_uuidv7_fallback()
