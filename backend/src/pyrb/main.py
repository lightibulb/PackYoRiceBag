"""Application composition root (P0.2 D4).

One of the three permitted wide-import files, alongside worker.py and
alembic/env.py. Contains wiring only: no business logic, no import-time connections,
no startup auto-migration (P0.3 D12).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from pyrb.config import Settings, get_settings
from pyrb.modules.config.api.routes import router as config_router
from pyrb.modules.fiscal.api.routes import router as fiscal_router
from pyrb.modules.iam.api.audit_routes import router as audit_router
from pyrb.modules.iam.api.operations_routes import router as operations_router
from pyrb.modules.iam.api.platform_audit_routes import router as platform_audit_router
from pyrb.modules.iam.api.routes import router as iam_router
from pyrb.modules.iam.application.rate_limit import TokenBucket
from pyrb.modules.mdm.api.import_routes import router as mdm_import_router
from pyrb.modules.mdm.api.product_routes import router as mdm_product_router
from pyrb.modules.mdm.api.routes import router as mdm_router
from pyrb.modules.mdm.api.uom_routes import router as mdm_uom_router
from pyrb.modules.org.api.location_routes import router as org_location_router
from pyrb.modules.org.api.routes import router as org_router
from pyrb.modules.procurement.api.routes import router as procurement_router
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.log import configure_logging
from pyrb.platform.web.body_limit import RequestBodyLimitMiddleware
from pyrb.platform.web.errors import register_exception_handlers
from pyrb.platform.web.health import router as health_router
from pyrb.platform.web.middleware import RequestContextMiddleware

logger = logging.getLogger("pyrb.app")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Tests pass an explicit Settings for isolation; the ASGI entrypoint uses the cached
    environment-backed Settings. Engine creation is lazy, so the app starts without PostgreSQL.
    """
    resolved = settings if settings is not None else get_settings()
    configure_logging(resolved.logging)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(resolved.database)
        application.state.db_engine = engine
        application.state.session_factory = create_session_factory(engine)
        application.state.login_rate_limiter = TokenBucket(
            rate=resolved.security.login_rate_per_minute / 60.0,
            burst=resolved.security.login_rate_burst,
        )
        logger.info(
            "application.startup",
            extra={
                "service": resolved.logging.service,
                "environment": resolved.app.environment,
            },
        )
        try:
            yield
        finally:
            engine.dispose()
            logger.info("application.shutdown")

    application = FastAPI(
        title=resolved.app.name,
        version=resolved.app.version,
        debug=resolved.app.debug,
        lifespan=lifespan,
        docs_url="/docs" if resolved.app.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if resolved.app.docs_enabled else None,
    )
    application.state.settings = resolved

    # F6: hard body limit BEFORE route buffering (1 MiB, matches the CSV cap).
    # Registered first so RequestContextMiddleware is outermost: oversized-body
    # rejections still get correlation context, X-Request-ID, and an access log.
    application.add_middleware(RequestBodyLimitMiddleware, max_bytes=1_048_576)
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(iam_router)
    application.include_router(org_router)
    application.include_router(org_location_router)
    application.include_router(audit_router)
    application.include_router(platform_audit_router)
    application.include_router(operations_router)
    application.include_router(fiscal_router)
    application.include_router(config_router)
    application.include_router(mdm_router)
    application.include_router(mdm_product_router)
    application.include_router(mdm_uom_router)
    application.include_router(mdm_import_router)
    application.include_router(procurement_router)

    return application
