"""Unit tests for the Render entrypoint adapter (no database or network)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "render_entrypoint.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("render_entrypoint", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def entrypoint() -> ModuleType:
    return _load_script()


def test_normalize_owner_url_switches_to_psycopg_and_preserves_query(
    entrypoint: ModuleType,
) -> None:
    raw = "postgresql://pyrb_owner:owner%2Fsecret@db.internal:5432/pyrb?sslmode=require"
    normalized = entrypoint.normalize_owner_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    assert "sslmode=require" in normalized
    assert "db.internal:5432/pyrb" in normalized
    assert "owner%2Fsecret" in normalized


def test_app_database_url_uses_least_privilege_role_and_encodes_base64_password(
    entrypoint: ModuleType,
) -> None:
    owner = "postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb?sslmode=require"
    app_password = "B0jrphAPOY7pg92AN0c9MN4yecczLMdwnx4OkA1KF+k/="
    built = entrypoint.build_app_database_url(owner, app_password)
    assert built.startswith("postgresql+psycopg://pyrb_app:")
    assert "pyrb_owner" not in built
    assert "owner-secret" not in built
    assert "sslmode=require" in built
    assert "%2F" in built and "%3D" in built
    # Parsing the rendered URL must recover the exact generated secret.
    from sqlalchemy.engine import make_url

    parsed = make_url(built)
    assert parsed.username == "pyrb_app"
    assert parsed.password == app_password
    assert parsed.host == "db.internal"
    assert parsed.port == 5432
    assert parsed.database == "pyrb"


def test_invalid_or_incomplete_database_urls_fail_without_secrets(
    entrypoint: ModuleType,
) -> None:
    for bad in (
        "",
        "sqlite:///tmp/db",
        "postgresql://user@host:5432/db",
        "postgresql://user:secret@host:5432",
        "not-a-url",
    ):
        with pytest.raises(entrypoint.RenderConfigError) as exc:
            entrypoint.normalize_owner_url(bad)
        assert "secret" not in str(exc.value)


def test_runtime_environment_uses_app_role_and_strips_owner_and_role_secrets(
    entrypoint: ModuleType,
) -> None:
    base = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "app-secret-" + "a" * 24,
        "PYRB_REPORT_PASSWORD": "report-secret-" + "b" * 24,
        "PYRB_APP__ENVIRONMENT": "production",
        "PATH": "/usr/bin",
    }
    env = entrypoint.build_app_environment(
        base,
        base["PYRB_RENDER_OWNER_URL"],
        base["PYRB_APP_PASSWORD"],
    )
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")
    assert "pyrb_owner" not in env["PYRB_DATABASE__URL"]
    assert "owner-secret" not in env["PYRB_DATABASE__URL"]
    assert env["PYRB_APP__ENVIRONMENT"] == "production"
    assert env["PATH"] == "/usr/bin"
    for stripped in (
        "PYRB_RENDER_OWNER_URL",
        "PYRB_APP_PASSWORD",
        "PYRB_REPORT_PASSWORD",
    ):
        assert stripped not in env
    # The input mapping must not be mutated.
    assert "PYRB_RENDER_OWNER_URL" in base


def test_migrate_environment_uses_normalized_owner_url_and_keeps_role_passwords(
    entrypoint: ModuleType,
) -> None:
    base = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner%2Fsecret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "a" * 24,
        "PYRB_REPORT_PASSWORD": "b" * 24,
        "PYRB_BOOTSTRAP_PASSWORD": "c" * 24,
    }
    env = entrypoint.build_migrate_environment(base, base["PYRB_RENDER_OWNER_URL"])
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_owner:")
    assert "PYRB_RENDER_OWNER_URL" not in env
    assert env["PYRB_APP_PASSWORD"] == "a" * 24
    assert env["PYRB_REPORT_PASSWORD"] == "b" * 24
    assert "PYRB_BOOTSTRAP_PASSWORD" not in env


def test_uvicorn_command_is_single_worker_bind_all_and_trusts_proxy_headers(
    entrypoint: ModuleType,
) -> None:
    command = entrypoint.build_uvicorn_command(10000)
    assert "--host" in command
    assert command[command.index("--host") + 1] == ".".join(["0", "0", "0", "0"])
    assert "--port" in command
    assert command[command.index("--port") + 1] == "10000"
    assert "--workers" in command
    assert command[command.index("--workers") + 1] == "1"
    assert "--proxy-headers" in command
    assert "--forwarded-allow-ips" in command
    assert command[command.index("--forwarded-allow-ips") + 1] == "*"


def test_port_parsing_defaults_and_rejects_invalid_values(entrypoint: ModuleType) -> None:
    assert entrypoint.parse_port({}) == 10000
    assert entrypoint.parse_port({"PORT": "4321"}) == 4321
    for bad in ("0", "65536", "not-a-port"):
        with pytest.raises(entrypoint.RenderConfigError):
            entrypoint.parse_port({"PORT": bad})


def test_entrypoint_dispatches_bootstrap_without_leaking_owner_env(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_exec(executable: str, command: list[str], env: dict[str, str]) -> None:
        calls.append((command, env))
        raise RuntimeError("stop-after-exec")

    monkeypatch.setattr(entrypoint.os, "chdir", lambda _path: None)
    monkeypatch.setattr(entrypoint.os, "execvpe", fake_exec)
    base = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "app-secret-" + "a" * 24,
        "PYRB_REPORT_PASSWORD": "report-secret-" + "b" * 24,
        "PYRB_BOOTSTRAP_PASSWORD": "bootstrap-secret-" + "c" * 24,
    }
    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_bootstrap(base, ["--login", "owner@example.com"])
    command, env = calls[0]
    assert command[1:4] == ["-m", "pyrb.modules.iam.bootstrap", "--login"]
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")
    assert "PYRB_RENDER_OWNER_URL" not in env
    assert "PYRB_REPORT_PASSWORD" not in env
    assert env["PYRB_BOOTSTRAP_PASSWORD"].startswith("bootstrap-secret-")


def test_run_migrate_runs_alembic_then_provisioning_with_normalized_owner_url(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], Path, dict[str, str]]] = []

    class _Result:
        def __init__(self, returncode: int) -> None:
            self.returncode = returncode

    def fake_run(
        command: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        check: bool,
    ) -> _Result:
        assert check is False
        calls.append((command, cwd, env))
        return _Result(0)

    monkeypatch.setattr(entrypoint.subprocess, "run", fake_run)
    base = {
        "PYRB_RENDER_OWNER_URL": (
            "postgresql://pyrb_owner:owner%2Fsecret@db.internal:5432/pyrb?sslmode=require"
        ),
        "PYRB_APP_PASSWORD": "a" * 24,
        "PYRB_REPORT_PASSWORD": "b" * 24,
        "PYRB_BOOTSTRAP_PASSWORD": "c" * 24,
    }
    assert entrypoint.run_migrate(base) == 0
    assert [command[1:] for command, _cwd, _env in calls] == [
        ["-m", "alembic", "upgrade", "head"],
        [str(entrypoint.PROVISION_SCRIPT)],
    ]
    for _command, cwd, env in calls:
        assert cwd == entrypoint.BACKEND_ROOT
        assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_owner:")
        assert "sslmode=require" in env["PYRB_DATABASE__URL"]
        assert "PYRB_RENDER_OWNER_URL" not in env
        assert "PYRB_BOOTSTRAP_PASSWORD" not in env
        assert env["PYRB_APP_PASSWORD"] == "a" * 24
        assert env["PYRB_REPORT_PASSWORD"] == "b" * 24


def test_run_migrate_stops_on_failure_and_requires_role_passwords(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    class _Result:
        def __init__(self, returncode: int) -> None:
            self.returncode = returncode

    def fake_run(
        command: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        check: bool,
    ) -> _Result:
        calls.append(command)
        return _Result(3 if len(calls) == 1 else 0)

    monkeypatch.setattr(entrypoint.subprocess, "run", fake_run)
    base = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "a" * 24,
        "PYRB_REPORT_PASSWORD": "b" * 24,
    }
    assert entrypoint.run_migrate(base) == 3
    assert len(calls) == 1, "provisioning must not run after a failed migration"
    calls.clear()
    missing = dict(base)
    missing.pop("PYRB_REPORT_PASSWORD")
    assert entrypoint.run_migrate(missing) == 1
    assert calls == []


def test_run_serve_execs_single_uvicorn_with_scrubbed_environment(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, str]]] = []
    chdir_calls: list[Path] = []

    def fake_chdir(path: Path) -> None:
        chdir_calls.append(path)

    def fake_exec(executable: str, command: list[str], env: dict[str, str]) -> None:
        calls.append((command, env))
        raise RuntimeError("stop-after-exec")

    monkeypatch.setattr(entrypoint.os, "chdir", fake_chdir)
    monkeypatch.setattr(entrypoint.os, "execvpe", fake_exec)
    base = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "app-secret-" + "a" * 24,
        "PYRB_REPORT_PASSWORD": "report-secret-" + "b" * 24,
        "PYRB_BOOTSTRAP_PASSWORD": "bootstrap-secret-" + "c" * 24,
        "PORT": "4321",
        "PYRB_APP__ENVIRONMENT": "production",
    }
    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_serve(base)
    assert chdir_calls == [entrypoint.BACKEND_ROOT]
    command, env = calls[0]
    assert command[1:4] == ["-m", "uvicorn", "pyrb.main:create_app"]
    assert command[command.index("--port") + 1] == "4321"
    assert command[command.index("--workers") + 1] == "1"
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")
    for stripped in (
        "PYRB_RENDER_OWNER_URL",
        "PYRB_APP_PASSWORD",
        "PYRB_REPORT_PASSWORD",
        "PYRB_BOOTSTRAP_PASSWORD",
    ):
        assert stripped not in env
    assert env["PORT"] == "4321"


def test_render_database_url_alias_is_supported_and_scrubbed(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, str]] = []

    def fake_exec(executable: str, command: list[str], env: dict[str, str]) -> None:
        calls.append(env)
        raise RuntimeError("stop-after-exec")

    monkeypatch.setattr(entrypoint.os, "chdir", lambda _path: None)
    monkeypatch.setattr(entrypoint.os, "execvpe", fake_exec)
    base = {
        "DATABASE_URL": "postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb",
        "PYRB_APP_PASSWORD": "app-secret-" + "a" * 24,
        "PYRB_REPORT_PASSWORD": "report-secret-" + "b" * 24,
    }
    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_serve(base)
    env = calls[0]
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")
    assert "DATABASE_URL" not in env
    assert "PYRB_RENDER_OWNER_URL" not in env
    migrate_env = entrypoint.build_migrate_environment(base, base["DATABASE_URL"])
    assert migrate_env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_owner:")
    assert "DATABASE_URL" not in migrate_env
    assert "PYRB_RENDER_OWNER_URL" not in migrate_env


def test_default_command_selects_render_worker_private_and_local_modes(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_exec(executable: str, command: list[str], env: dict[str, str]) -> None:
        calls.append((command, env))
        raise RuntimeError("stop-after-exec")

    monkeypatch.setattr(entrypoint.os, "chdir", lambda _path: None)
    monkeypatch.setattr(entrypoint.os, "execvpe", fake_exec)
    runtime_env = {
        "PYRB_RENDER_OWNER_URL": ("postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb"),
        "PYRB_APP_PASSWORD": "app-secret-" + "a" * 24,
        "PORT": "4321",
    }
    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_default({**runtime_env, "RENDER": "true", "RENDER_SERVICE_TYPE": "pserv"})
    command, env = calls.pop()
    assert command[1:4] == ["-m", "uvicorn", "pyrb.main:create_app"]
    assert command[command.index("--port") + 1] == "4321"
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")

    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_default({**runtime_env, "RENDER": "true", "RENDER_SERVICE_TYPE": "worker"})
    command, _env = calls.pop()
    assert command[1:] == ["-m", "pyrb.worker"]

    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_default({"PATH": "/usr/bin"})
    command, env = calls.pop()
    assert command[1:4] == ["-m", "uvicorn", "pyrb.main:create_app"]
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "8000"
    assert command[command.index("--workers") + 1] == "1"
    assert "--proxy-headers" not in command
    assert env == {"PATH": "/usr/bin"}

    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.run_default({"PYRB_RENDER_ROLE": "serve", **runtime_env})
    command, _env = calls.pop()
    assert command[1:4] == ["-m", "uvicorn", "pyrb.main:create_app"]
    assert entrypoint.run_default({"PYRB_RENDER_ROLE": "bogus", **runtime_env}) == 2


def test_main_exposes_default_command_and_rejects_bad_usage(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    monkeypatch.setattr(entrypoint, "run_default", lambda _env: seen.append(["default"]) or 0)
    assert entrypoint.main(["default"]) == 0
    assert seen == [["default"]]
    assert entrypoint.main(["default", "extra"]) == 2
    assert entrypoint.main([]) == 2


def test_entrypoint_dispatches_heartbeat_with_least_privilege_environment(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_exec(executable: str, command: list[str], env: dict[str, str]) -> None:
        calls.append((command, env))
        raise RuntimeError("stop-after-exec")

    monkeypatch.setattr(entrypoint.os, "chdir", lambda _path: None)
    monkeypatch.setattr(entrypoint.os, "execvpe", fake_exec)
    monkeypatch.setenv(
        "PYRB_RENDER_OWNER_URL",
        "postgresql://pyrb_owner:owner-secret@db.internal:5432/pyrb",
    )
    monkeypatch.setenv("PYRB_APP_PASSWORD", "app-secret-" + "a" * 24)
    monkeypatch.setenv("PYRB_REPORT_PASSWORD", "report-secret-" + "b" * 24)
    with pytest.raises(RuntimeError, match="stop-after-exec"):
        entrypoint.main(
            [
                "heartbeat",
                "--org-id",
                "00000000-0000-0000-0000-000000000000",
                "--kind",
                "backup",
                "--outcome",
                "success",
            ]
        )
    command, env = calls[0]
    assert command[1:] == [
        str(entrypoint.HEARTBEAT_SCRIPT),
        "--org-id",
        "00000000-0000-0000-0000-000000000000",
        "--kind",
        "backup",
        "--outcome",
        "success",
    ]
    assert env["PYRB_DATABASE__URL"].startswith("postgresql+psycopg://pyrb_app:")
    assert "PYRB_RENDER_OWNER_URL" not in env
    assert "PYRB_APP_PASSWORD" not in env
