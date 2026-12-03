# Unit tests for structured logging, redaction, and correlation context.

from __future__ import annotations

import json
import logging

from pyrb.config import LoggingSettings
from pyrb.platform.log import (
    JsonFormatter,
    configure_logging,
    get_correlation_id,
    reset_correlation_id,
    scrub,
    set_correlation_id,
)


def test_scrub_removes_credentials_from_dsn() -> None:
    text = "connect postgresql+psycopg://user:pass@host/db failed"
    out = scrub(text)
    assert "pass" not in out
    assert "***" in out


def test_scrub_masks_key_value_secrets() -> None:
    out = scrub("login password=hunter2 token=abc")
    assert "hunter2" not in out
    assert "abc" not in out


def test_json_formatter_emits_single_line_json() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord("pyrb.test", logging.INFO, __file__, 1, "hello", None, None)
    line = formatter.format(record)
    payload = json.loads(line)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert "correlation_id" in payload


def test_extra_fields_are_allowlisted() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord("pyrb.test", logging.INFO, __file__, 1, "m", None, None)
    record.password = "should-not-appear"
    record.operation = "post_receipt"
    line = formatter.format(record)
    payload = json.loads(line)
    assert "password" not in payload
    assert payload["operation"] == "post_receipt"


def test_correlation_id_context() -> None:
    token = set_correlation_id("cid-123")
    try:
        assert get_correlation_id() == "cid-123"
    finally:
        reset_correlation_id(token)


def test_configure_logging_is_idempotent() -> None:
    settings = LoggingSettings(level="WARNING", format="json")
    configure_logging(settings)
    first = len(logging.getLogger().handlers)
    configure_logging(settings)
    second = len(logging.getLogger().handlers)
    assert first == second == 1
