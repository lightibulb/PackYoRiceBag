"""Centralized configuration. P0.2 D8: PYRB_ prefix, double-underscore nesting."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from pyrb import __version__

Environment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
LogFormat = Literal["json", "console"]

DB_URL_PREFIX = "postgresql+psycopg://"


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = "PackYoRiceBag"
    environment: Environment = "development"
    debug: bool = False
    version: str = __version__
    api_prefix: str = "/api/v1"
    docs_enabled: bool = True


class ServerSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)


class DatabaseSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    pool_size: int = Field(default=5, ge=1, le=50)
    max_overflow: int = Field(default=5, ge=0, le=50)
    pool_timeout_seconds: int = Field(default=30, ge=1, le=300)
    pool_recycle_seconds: int = Field(default=1800, ge=60)
    echo: bool = False
    statement_timeout_ms: int = Field(default=30000, ge=1000, le=300000)
    idle_in_transaction_session_timeout_ms: int = Field(default=60000, ge=1000, le=600000)

    @field_validator("url")
    @classmethod
    def _postgres_only(cls, value: str) -> str:
        if not value.startswith(DB_URL_PREFIX):
            raise ValueError(
                "database url must start with postgresql+psycopg:// "
                "(P0.3 ADR-DB-001; SQLite is forbidden)"
            )
        return value


class LoggingSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    level: LogLevel = "INFO"
    format: LogFormat = "json"
    service: str = "pyrb"


class SecuritySettings(BaseModel):
    """Authentication and session settings (P1.1c, ADR-010)."""

    model_config = ConfigDict(frozen=True)

    secret_key: SecretStr | None = None
    cookie_secure: bool = False
    session_idle_timeout_minutes: int = Field(default=120, ge=1, le=1440)
    session_absolute_timeout_days: int = Field(default=7, ge=1, le=30)
    login_rate_per_minute: int = Field(default=10, ge=1, le=1000)
    login_rate_burst: int = Field(default=5, ge=1, le=100)
    lockout_max_failed_attempts: int = Field(default=5, ge=1, le=100)
    lockout_duration_minutes: int = Field(default=15, ge=1, le=1440)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PYRB_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
        frozen=True,
    )

    app: AppSettings = AppSettings()
    server: ServerSettings = ServerSettings()
    logging: LoggingSettings = LoggingSettings()
    security: SecuritySettings = SecuritySettings()
    # Required: with no PYRB_DATABASE__URL this raises ValidationError at startup.
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)  # type: ignore[arg-type]

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.app.environment != "production":
            return self
        if self.app.debug:
            raise ValueError("app.debug must be false in production")
        if self.app.docs_enabled:
            raise ValueError("app.docs_enabled must be false in production")
        if self.logging.format != "json":
            raise ValueError("logging.format must be json in production")
        if self.logging.level == "DEBUG":
            raise ValueError("logging.level DEBUG is not allowed in production")
        if self.database.echo:
            raise ValueError("database.echo must be false in production")
        if not self.security.cookie_secure:
            raise ValueError("security.cookie_secure must be true in production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached accessor used only by the ASGI entrypoint. Tests build Settings directly."""
    return Settings()
