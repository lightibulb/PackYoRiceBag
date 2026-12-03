# Unit tests for configuration loading and validation.
# No database, no network.

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from pyrb.config import DatabaseSettings, Settings

VALID_URL = "postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb"


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYRB_DATABASE__URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)



def test_sqlite_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        DatabaseSettings(url="sqlite:///./pyrb.db")


def test_env_override_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    monkeypatch.setenv("PYRB_APP__ENVIRONMENT", "test")
    settings = Settings(_env_file=None)
    assert settings.database.url == VALID_URL
    assert settings.app.environment == "test"


def test_unknown_env_key_is_rejected(tmp_path: Path) -> None:
    # pydantic-settings forbids unknown keys from a .env FILE (not from os.environ).
    env_file = tmp_path / ".env"
    env_file.write_text(f"PYRB_DATABASE__URL={VALID_URL}\nPYRB_NOT_A_FIELD=1\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        Settings(_env_file=env_file)


def test_production_rejects_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    monkeypatch.setenv("PYRB_APP__ENVIRONMENT", "production")
    monkeypatch.setenv("PYRB_APP__DEBUG", "true")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_pool_bounds_are_validated() -> None:
    with pytest.raises(ValidationError):
        DatabaseSettings(url=VALID_URL, pool_size=0)
