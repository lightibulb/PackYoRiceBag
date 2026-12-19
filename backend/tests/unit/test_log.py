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
    scrub_value,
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


def test_scrub_masks_quoted_json_keys_and_values() -> None:
    out = scrub('{"login_identity":"alice","password":"hunter2","token": "abc def"}')
    assert "hunter2" not in out
    assert "abc def" not in out
    assert '"password":"***"' in out
    assert '"token": "***"' in out


def test_scrub_redacts_entire_authorization_header_value() -> None:
    out = scrub("Authorization: Bearer very.secret.token\nX-Other: visible")
    assert "Bearer" not in out
    assert "very.secret.token" not in out
    assert "X-Other: visible" in out

    quoted = scrub('{"Authorization":"Bearer quoted secret","ok":true}')
    assert "Bearer" not in quoted
    assert "quoted secret" not in quoted
    assert '"ok":true' in quoted


def test_scrub_value_recurses_and_scrubs_embedded_strings() -> None:
    value = {
        "operation": "login",
        "password": "hunter2",
        "nested": {
            "api_key": "key-value",
            "note": "Authorization: Bearer nested-token",
        },
        "items": ["password=inline-secret", {"secret": "structured-secret"}],
    }
    out = scrub_value(value)
    assert out["operation"] == "login"
    assert out["password"] == "***"
    assert out["nested"]["api_key"] == "***"
    assert "nested-token" not in out["nested"]["note"]
    assert "inline-secret" not in out["items"][0]
    assert out["items"][1]["secret"] == "***"


def test_json_formatter_scrubs_allowlisted_extras_and_correlation() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        "pyrb.test",
        logging.INFO,
        __file__,
        1,
        'login {"password":"message-secret"}',
        None,
        None,
    )
    record.operation = "token=extra-secret"
    record.module = {"password": "nested-secret", "name": "iam"}
    record.path = "/api/v1/auth/login?token=query-secret"
    token = set_correlation_id("Authorization: Bearer correlation-secret")
    try:
        payload = json.loads(formatter.format(record))
    finally:
        reset_correlation_id(token)

    assert "message-secret" not in payload["message"]
    assert payload["operation"] == "token=***"
    assert payload["module"] == {"password": "***", "name": "iam"}
    assert "query-secret" not in payload["path"]
    assert "correlation-secret" not in payload["correlation_id"]
    assert "Bearer" not in payload["correlation_id"]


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
