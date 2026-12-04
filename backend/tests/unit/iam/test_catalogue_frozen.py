"""R6 mitigation: pin the P1.2 catalogue so 0003 replay is deterministic.

Migration 0003 iterates CATALOGUE. If CATALOGUE drifts, replay produces
different rows. This test is the CI-enforced guarantee that the 17
organization-scoped codes remain byte-identical. Platform codes (added by
0004) are explicitly excluded from CATALOGUE.
"""

from __future__ import annotations

from pyrb.modules.iam.application.permissions import CATALOGUE, PLATFORM_CATALOGUE

# The exact 17 codes seeded by merged migration 0003. Do NOT edit this list
# without a new corrective migration and an ADR.
FROZEN_P12_CODES = frozenset(
    {
        "iam:users.read",
        "iam:users.create",
        "iam:users.update",
        "iam:users.deactivate",
        "iam:users.activate",
        "iam:roles.read",
        "iam:roles.create",
        "iam:roles.update",
        "iam:roles.deactivate",
        "iam:roles.permissions.assign",
        "iam:roles.permissions.revoke",
        "iam:users.roles.grant",
        "iam:users.roles.revoke",
        "iam:permissions.read",
        "iam:memberships.read",
        "iam:memberships.grant",
        "iam:memberships.revoke",
    }
)

FROZEN_PLATFORM_CODES = frozenset(
    {
        "iam:platform.users.deactivate",
        "iam:platform.users.activate",
    }
)


def test_catalogue_contains_exactly_the_frozen_p12_codes() -> None:
    """0003 replay determinism: CATALOGUE must not drift."""
    actual = frozenset(code for code, _ in CATALOGUE)
    assert actual == FROZEN_P12_CODES, (
        f"CATALOGUE drifted from the frozen P1.2 set. "
        f"Added: {actual - FROZEN_P12_CODES}, "
        f"Removed: {FROZEN_P12_CODES - actual}"
    )


def test_platform_codes_are_disjoint_from_catalogue() -> None:
    """Platform codes must never enter CATALOGUE (0003 seeds only CATALOGUE)."""
    org_codes = frozenset(code for code, _ in CATALOGUE)
    plat_codes = frozenset(code for code, _ in PLATFORM_CATALOGUE)
    assert org_codes.isdisjoint(plat_codes)


def test_platform_catalogue_is_frozen() -> None:
    """0004 replay determinism."""
    actual = frozenset(code for code, _ in PLATFORM_CATALOGUE)
    assert actual == FROZEN_PLATFORM_CODES


def test_all_codes_follow_convention() -> None:
    import re

    pattern = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")
    for code, desc in CATALOGUE:
        assert pattern.match(code), f"Code format violation: {code}"
        assert desc.strip(), f"Empty description for {code}"
    for code, desc in PLATFORM_CATALOGUE:
        assert pattern.match(code), f"Code format violation: {code}"
        assert desc.strip(), f"Empty description for {code}"
