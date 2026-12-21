# Minimal worker entrypoint tests. No database or network.
from __future__ import annotations

from threading import Event

from pyrb import worker
from pyrb.config import DatabaseSettings, Settings
from pyrb.platform.errors import InfrastructureError

VALID_URL = "postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb"


class _FakeEngine:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    def dispose(self) -> None:
        self._events.append("dispose")


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database=DatabaseSettings(url=VALID_URL),
    )


def test_run_worker_checks_database_and_disposes(monkeypatch) -> None:
    events: list[str] = []
    monkeypatch.setattr(worker, "configure_logging", lambda _logging: events.append("logging"))
    monkeypatch.setattr(
        worker,
        "create_database_engine",
        lambda _database: events.append("engine") or _FakeEngine(events),
    )
    monkeypatch.setattr(worker, "check_database", lambda _engine: events.append("check"))
    stop = Event()
    stop.set()

    worker.run_worker(_settings(), stop)

    assert events == ["logging", "engine", "check", "dispose"]


def test_main_returns_failure_when_database_unavailable(monkeypatch) -> None:
    installed: list[int] = []
    monkeypatch.setattr(worker, "get_settings", _settings)
    monkeypatch.setattr(worker.signal, "signal", lambda signum, _handler: installed.append(signum))
    monkeypatch.setattr(
        worker,
        "run_worker",
        lambda _settings, _stop: (_ for _ in ()).throw(
            InfrastructureError("Database connectivity check failed.")
        ),
    )

    assert worker.main() == 1
    assert worker.signal.SIGTERM in installed
    assert worker.signal.SIGINT in installed


def test_main_returns_zero_on_clean_shutdown(monkeypatch) -> None:
    monkeypatch.setattr(worker, "get_settings", _settings)
    monkeypatch.setattr(worker.signal, "signal", lambda _signum, _handler: None)
    monkeypatch.setattr(worker, "run_worker", lambda _settings, _stop: None)

    assert worker.main() == 0
