# Unit tests for security/session configuration (P1.1c).
from __future__ import annotations

import pytest
from pydantic import ValidationError

from pyrb.config import SecuritySettings, Settings

VALID_URL = "postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb"


def test_cookie_secure_defaults_false_for_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    settings = Settings(_env_file=None)
    assert settings.security.cookie_secure is False


def test_session_timeouts_have_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    settings = Settings(_env_file=None)
    assert settings.security.session_idle_timeout_minutes == 120
    assert settings.security.session_absolute_timeout_days == 7


def test_production_requires_secure_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    monkeypatch.setenv("PYRB_APP__ENVIRONMENT", "production")
    monkeypatch.setenv("PYRB_APP__DOCS_ENABLED", "false")
    monkeypatch.setenv("PYRB_SECURITY__COOKIE_SECURE", "false")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_production_accepts_secure_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    monkeypatch.setenv("PYRB_APP__ENVIRONMENT", "production")
    monkeypatch.setenv("PYRB_APP__DOCS_ENABLED", "false")
    monkeypatch.setenv("PYRB_SECURITY__COOKIE_SECURE", "true")
    settings = Settings(_env_file=None)
    assert settings.security.cookie_secure is True


def test_idle_timeout_bounds_are_validated() -> None:
    with pytest.raises(ValidationError):
        SecuritySettings(session_idle_timeout_minutes=0)
