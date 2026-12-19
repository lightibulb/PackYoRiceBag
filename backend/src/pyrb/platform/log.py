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
    r"""(?ix)
    (?<![A-Za-z0-9_])
    (?P<prefix>
        (?P<keyquote>["']?)
        (?:password|passwd|pwd|secret|token|api[_-]?key)
        (?P=keyquote)
        \s*[=:]\s*
    )
    (?P<value>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;}\]]+)
    """
)
_AUTHORIZATION = re.compile(
    r"""(?i)(?<![A-Za-z0-9_])
    (?P<prefix>["']?authorization["']?\s*[=:]\s*)
    (?P<value>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\r\n,;}\]]+)
    """,
    re.VERBOSE,
)
_URL_CREDENTIALS = re.compile(r"://[^/\s:@]+:[^/\s@]+@")
_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "cookie",
    "csrf",
)
_MAX_SCRUB_DEPTH = 12


def _redact_authorization(match: re.Match[str]) -> str:
    value = match.group("value")
    if value[:1] in ("'", '"'):
        quote = value[0]
        return f"{match.group('prefix')}{quote}{_REDACTED}{quote}"
    return match.group("prefix") + _REDACTED


def _redact_key_value(match: re.Match[str]) -> str:
    value = match.group("value")
    if value[:1] in ("'", '"'):
        quote = value[0]
        return f"{match.group('prefix')}{quote}{_REDACTED}{quote}"
    return match.group("prefix") + _REDACTED


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower().replace("-", "_")
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def scrub_value(value: Any, *, _depth: int = 0) -> Any:
    """Recursively scrub structured log values before JSON serialization."""
    if _depth > _MAX_SCRUB_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {
            key: (
                _REDACTED if _is_sensitive_key(str(key)) else scrub_value(item, _depth=_depth + 1)
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [scrub_value(item, _depth=_depth + 1) for item in value]
    if isinstance(value, str):
        return scrub(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return scrub(str(value))


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def set_correlation_id(value: str) -> Any:
    return _correlation_id.set(value)


def reset_correlation_id(token: Any) -> None:
    _correlation_id.reset(token)


def scrub(text: str) -> str:
    text = _URL_CREDENTIALS.sub(f"://{_REDACTED}:{_REDACTED}@", text)
    text = _AUTHORIZATION.sub(_redact_authorization, text)
    return _KV_SECRET.sub(_redact_key_value, text)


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
                payload[key] = scrub_value(record.__dict__[key])
        payload["correlation_id"] = scrub_value(get_correlation_id())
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
