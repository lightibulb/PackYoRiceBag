# P24-13 regression gate. UUIDv7's leading hex is a millisecond TIMESTAMP:
# hex[:10] keeps only its top 40 bits, so every value produced inside the same
# 256ms window is IDENTICAL. Test fixtures used that as a "unique" code and
# collided on uq_organization_code / uq_warehouse_org_code. Codes must use the
# RANDOM TAIL instead. No database required.
from __future__ import annotations

from pathlib import Path

from pyrb.platform.ids import uuid7

FIXTURES = (
    "integration/org/test_location_lifecycle.py",
    "integration/org/test_location_hierarchy.py",
    "integration/org/test_location_tenant_isolation.py",
    "integration/org/test_location_api.py",
    "integration/org/test_location_audit_atomicity.py",
    "concurrency/test_location_concurrency.py",
)
TESTS_ROOT = Path(__file__).resolve().parents[2]


def test_fixtures_do_not_use_the_timestamp_prefix() -> None:
    seen = 0
    for rel in FIXTURES:
        path = TESTS_ROOT / rel
        assert path.is_file(), f"missing fixture file: {rel}"
        text = path.read_text(encoding="utf-8")
        assert "uuid7()" in text, f"vacuous scan: {rel}"
        assert "uuid7().hex[:" not in text, f"timestamp-prefix code in {rel}"
        seen += 1
    assert seen == len(FIXTURES)


def test_random_tail_is_unique_across_a_burst() -> None:
    """A tight burst shares the timestamp prefix but not the random tail."""
    values = [uuid7() for _ in range(500)]
    tails = {value.hex[-16:] for value in values}
    assert len(tails) == 500
    # The prefix is NOT unique over the same burst; that is the whole hazard.
    prefixes = {value.hex[:10] for value in values}
    assert len(prefixes) < len(values)
