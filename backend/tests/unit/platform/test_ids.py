# Unit tests for platform UUIDv7 generator.
from __future__ import annotations

import uuid

from pyrb.platform.ids import uuid7


def test_uuid7_returns_uuid_object() -> None:
    val = uuid7()
    assert isinstance(val, uuid.UUID)


def test_uuid7_version_is_7() -> None:
    val = uuid7()
    assert val.version == 7


def test_uuid7_generates_unique_values() -> None:
    vals = {uuid7() for _ in range(100)}
    assert len(vals) == 100
