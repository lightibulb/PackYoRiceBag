"""Structured logging foundation (P0.2 D10).

Operational diagnostics only. This is NOT the ERP business audit trail.
"""

from __future__ import annotations

import json
import logging
import logging.config
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from pyrb.config import LoggingSettings

_correlation_id: ContextVar[str | None] = ContextVar("pyrb_correlation_id", default=None)

ALLOWED_EXTRA: frozenset[str] = frozenset(
    {
        "service",
        "environment",
        "user_id",
        "org_id",
        "branch_id",
        "module",
        "operation",
        "job_id",
        "idempotency_key",
        "document_number",
        "method",
        "path",
        "status_code",
        "duration_ms",
    }
)

_REDACTED = "***"
_KV_SECRET = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|authorization)\s*[=:]\s*\S+"
)
_URL_CREDENTIALS = re.compile(r"://[^/\s:@]+:[^/\s@]+@")


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def set_correlation_id(value: str) -> Any:
    return _correlation_id.set(value)


def reset_correlation_id(token: Any) -> None:
    _correlation_id.reset(token)


def scrub(text: str) -> str:
    text = _URL_CREDENTIALS.sub("://" + _REDACTED + ":" + _REDACTED + "@", text)
    return _KV_SECRET.sub(lambda m: m.group(1) + "=" + _REDACTED, text)


class JsonFormatter(logging.Formatter):
    """One JSON event per line. Extra fields are allowlisted, never dumped wholesale."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub(record.getMessage()),
        }
        for key in ALLOWED_EXTRA:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        payload["correlation_id"] = get_correlation_id()
        if record.exc_info:
            payload["exception"] = scrub(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, separators=(",", ":"))


class ConsoleFormatter(logging.Formatter):
    """Development-only readable format. Rejected in production by Settings validation."""

    def format(self, record: logging.LogRecord) -> str:
        base = f"{record.levelname:<8} {record.name}: {scrub(record.getMessage())}"
        if record.exc_info:
            base = base + "\n" + scrub(self.formatException(record.exc_info))
        return base


def configure_logging(settings: LoggingSettings) -> None:
    """Idempotent: dictConfig replaces handlers, so repeated calls never duplicate output."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    formatter = "json" if settings.format == "json" else "console"
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json": {"()": "pyrb.platform.log.JsonFormatter"},
                "console": {"()": "pyrb.platform.log.ConsoleFormatter"},
            },
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": formatter,
                }
            },
            "root": {"level": settings.level, "handlers": ["stdout"]},
            "loggers": {
                "uvicorn": {"level": "INFO", "handlers": [], "propagate": True},
                "uvicorn.error": {"level": "INFO", "handlers": [], "propagate": True},
                "uvicorn.access": {"level": "WARNING", "handlers": [], "propagate": True},
                "sqlalchemy.engine": {"level": "WARNING", "handlers": [], "propagate": True},
            },
        }
    )
