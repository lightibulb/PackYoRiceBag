"""Inventory HTTP facade placeholder.

P3.4 exposes receiving through procurement receipt endpoints; inventory has no
standalone HTTP routes yet. The router remains an empty typed surface so the
module keeps the standard four-layer layout.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])

__all__ = ["router"]
