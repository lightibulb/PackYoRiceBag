"""config public HTTP edge (ADR-026). Composition root imports the router from here."""

from __future__ import annotations

from pyrb.modules.config.api.routes import router

__all__ = ["router"]
