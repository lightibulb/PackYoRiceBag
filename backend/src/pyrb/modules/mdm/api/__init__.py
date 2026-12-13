"""mdm public HTTP edge (ADR-026). Composition root imports routers from here."""

from __future__ import annotations

from pyrb.modules.mdm.api.product_routes import router as product_router
from pyrb.modules.mdm.api.routes import router
from pyrb.modules.mdm.api.uom_routes import router as uom_router

__all__ = ["product_router", "router", "uom_router"]
