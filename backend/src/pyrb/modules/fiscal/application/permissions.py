"""Fiscal permission identifiers (P1.5). Seeded by migration 0012.

Deliberately NOT added to the frozen IAM CATALOGUE: migration 0003 iterates that
tuple, so extending it would change historical replay (audit finding R6).
"""

from __future__ import annotations

from typing import Final

FISCAL_YEARS_READ: Final = "fiscal:years.read"
FISCAL_YEARS_CREATE: Final = "fiscal:years.create"
FISCAL_YEARS_CLOSE: Final = "fiscal:years.close"
FISCAL_PERIODS_READ: Final = "fiscal:periods.read"
FISCAL_PERIODS_CREATE: Final = "fiscal:periods.create"
FISCAL_PERIODS_GENERATE: Final = "fiscal:periods.generate"
FISCAL_PERIODS_CLOSE: Final = "fiscal:periods.close"
FISCAL_PERIODS_REOPEN: Final = "fiscal:periods.reopen"

# Descriptions MUST match migration 0012.
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (FISCAL_YEARS_READ, "Read fiscal years."),
    (FISCAL_YEARS_CREATE, "Create a fiscal year."),
    (FISCAL_YEARS_CLOSE, "Close a fiscal year."),
    (FISCAL_PERIODS_READ, "Read fiscal periods."),
    (FISCAL_PERIODS_CREATE, "Create a period."),
    (FISCAL_PERIODS_GENERATE, "Generate periods."),
    (FISCAL_PERIODS_CLOSE, "Close a period."),
    (FISCAL_PERIODS_REOPEN, "Reopen a period."),
)
