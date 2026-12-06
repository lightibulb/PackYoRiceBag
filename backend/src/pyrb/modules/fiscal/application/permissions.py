"""Fiscal permission identifiers (P1.5). Seeded by migration 0012.

Deliberately NOT added to the frozen IAM CATALOGUE: migration 0003 iterates that
tuple, so extending it would change historical replay (audit finding R6).
"""

from __future__ import annotations

from typing import Final

FISCAL_YEARS_READ: Final = "fiscal:years.read"
FISCAL_YEARS_CREATE: Final = "fiscal:years.create"
FISCAL_PERIODS_READ: Final = "fiscal:periods.read"
FISCAL_PERIODS_CREATE: Final = "fiscal:periods.create"
FISCAL_PERIODS_GENERATE: Final = "fiscal:periods.generate"
FISCAL_PERIODS_CLOSE: Final = "fiscal:periods.close"
FISCAL_PERIODS_REOPEN: Final = "fiscal:periods.reopen"
