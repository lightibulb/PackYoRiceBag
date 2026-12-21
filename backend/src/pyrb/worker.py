"""Minimal worker composition root (ADR-012/ADR-013 deployment artifact).

No outbox/job tables or scheduled job handlers exist yet. This process validates
configuration, proves PostgreSQL connectivity, emits structured lifecycle logs,
and waits for SIGTERM/SIGINT. It registers no business work; scheduled payload
retention remains the documented operator cron/CLI until the table-driven
scheduler is implemented. It must not be described as completed background-job
processing.
"""

from __future__ import annotations

import logging
import signal
import threading
from types import FrameType

from pyrb.config import Settings, get_settings
from pyrb.platform.db import check_database, create_database_engine
from pyrb.platform.errors import InfrastructureError
from pyrb.platform.log import configure_logging

logger = logging.getLogger("pyrb.worker")


def run_worker(settings: Settings, stop: threading.Event) -> None:
    configure_logging(settings.logging)
    engine = create_database_engine(settings.database)
    try:
        check_database(engine)
        logger.info(
            "worker.startup",
            extra={
                "service": settings.logging.service,
                "environment": settings.app.environment,
            },
        )
        stop.wait()
    finally:
        engine.dispose()
        logger.info("worker.shutdown")


def main() -> int:
    settings = get_settings()
    stop = threading.Event()

    def _request_stop(signum: int, frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    try:
        run_worker(settings, stop)
    except InfrastructureError as exc:
        logger.error("worker.startup_failed: %s", exc.safe_detail)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
