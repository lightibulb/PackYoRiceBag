"""Procurement public HTTP edge (ADR-026). Composition root imports routers from here."""

from __future__ import annotations

from pyrb.modules.procurement.api.routes import router

__all__ = ["router"]
