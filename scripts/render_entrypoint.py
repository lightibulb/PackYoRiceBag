"""Render entrypoint adapter for the existing PackYoRiceBag images.

Render Blueprints cannot interpolate environment variables, and Render Postgres
provides ``postgresql://`` connection strings while the application accepts only
``postgresql+psycopg://``. This adapter:

* normalizes the Render owner connection string for the pre-deploy migration;
* runs the existing Alembic upgrade and least-privilege role provisioning;
* builds a ``pyrb_app`` URL for the API/worker/bootstrap processes and removes
  owner/report/role-secret environment variables before exec;
* starts one uvicorn worker bound to ``0.0.0.0:$PORT`` with proxy headers.

It never prints, logs, or writes credentials. The Compose commands in
``docker-compose.yml`` remain unchanged and do not use this adapter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from sqlalchemy.engine import URL, make_url

OWNER_URL_ENV = "PYRB_RENDER_OWNER_URL"
APP_PASSWORD_ENV = "PYRB_APP_PASSWORD"
REPORT_PASSWORD_ENV = "PYRB_REPORT_PASSWORD"
BOOTSTRAP_PASSWORD_ENV = "PYRB_BOOTSTRAP_PASSWORD"
APP_ROLE = "pyrb_app"
DB_URL_ENV = "PYRB_DATABASE__URL"
DEFAULT_PORT = 10000

BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
SCRIPTS_ROOT = Path(__file__).resolve().parent
PROVISION_SCRIPT = SCRIPTS_ROOT / "provision_ci_roles.py"
_COMMANDS = ("migrate", "serve", "worker", "bootstrap")


class RenderConfigError(RuntimeError):
    """Raised when required Render environment is missing or invalid."""


def _parse_postgres_url(raw: str, *, source: str) -> URL:
    if not raw:
        raise RenderConfigError(f"{source} must be set")
    try:
        url = make_url(raw)
    except Exception as exc:
        raise RenderConfigError(f"{source} must be a valid PostgreSQL URL") from exc
    if url.drivername not in {"postgresql", "postgres", "postgresql+psycopg"}:
        raise RenderConfigError(f"{source} must be a PostgreSQL URL")
    if not url.username or not url.password or not url.host or not url.database:
        raise RenderConfigError(
            f"{source} must include user, password, host, and database"
        )
    return url


def normalize_owner_url(owner_url: str) -> str:
    """Return the owner URL with the psycopg SQLAlchemy driver scheme."""
    url = _parse_postgres_url(owner_url, source=OWNER_URL_ENV)
    return url.set(drivername="postgresql+psycopg").render_as_string(
        hide_password=False
    )


def build_app_database_url(owner_url: str, app_password: str) -> str:
    """Build the least-privilege runtime URL from the owner URL's network parts."""
    if not app_password:
        raise RenderConfigError(f"{APP_PASSWORD_ENV} must be set")
    owner = _parse_postgres_url(owner_url, source=OWNER_URL_ENV)
    app_url = owner.set(
        drivername="postgresql+psycopg",
        username=APP_ROLE,
        password=app_password,
    )
    return app_url.render_as_string(hide_password=False)


def parse_port(env: Mapping[str, str]) -> int:
    raw = env.get("PORT", str(DEFAULT_PORT))
    try:
        port = int(raw)
    except (TypeError, ValueError) as exc:
        raise RenderConfigError("PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise RenderConfigError("PORT must be between 1 and 65535")
    return port


def build_uvicorn_command(port: int) -> list[str]:
    """Single worker bound to all interfaces on Render's assigned port."""
    return [
        sys.executable,
        "-m",
        "uvicorn",
        "pyrb.main:create_app",
        "--factory",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
        "--workers",
        "1",
        "--proxy-headers",
        "--forwarded-allow-ips",
        "*",
    ]


def build_migrate_environment(
    base_env: Mapping[str, str],
    owner_url: str,
) -> dict[str, str]:
    """Environment for Alembic + role provisioning (owner connection only)."""
    env = dict(base_env)
    env[DB_URL_ENV] = normalize_owner_url(owner_url)
    env.pop(OWNER_URL_ENV, None)
    env.pop(BOOTSTRAP_PASSWORD_ENV, None)
    return env


def build_app_environment(
    base_env: Mapping[str, str],
    owner_url: str,
    app_password: str,
    *,
    keep_bootstrap_password: bool = False,
) -> dict[str, str]:
    """Environment for the runtime application (pyrb_app, no owner/report secrets)."""
    env = dict(base_env)
    env[DB_URL_ENV] = build_app_database_url(owner_url, app_password)
    for secret_key in (OWNER_URL_ENV, APP_PASSWORD_ENV, REPORT_PASSWORD_ENV):
        env.pop(secret_key, None)
    if not keep_bootstrap_password:
        env.pop(BOOTSTRAP_PASSWORD_ENV, None)
    return env


def run_migrate(base_env: Mapping[str, str]) -> int:
    try:
        env = build_migrate_environment(base_env, base_env.get(OWNER_URL_ENV, ""))
    except RenderConfigError as exc:
        sys.stderr.write(f"render configuration error: {exc}\n")
        return 1
    if not env.get(APP_PASSWORD_ENV) or not env.get(REPORT_PASSWORD_ENV):
        sys.stderr.write(
            "render configuration error: role password environment must be set\n"
        )
        return 1
    commands = (
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        [sys.executable, str(PROVISION_SCRIPT)],
    )
    for command in commands:
        result = subprocess.run(
            command,
            cwd=BACKEND_ROOT,
            env=env,
            check=False,
        )
        if result.returncode != 0:
            return result.returncode
    return 0


def _runtime_env_and_port(
    base_env: Mapping[str, str],
) -> tuple[dict[str, str], int] | None:
    try:
        runtime_env = build_app_environment(
            base_env,
            base_env.get(OWNER_URL_ENV, ""),
            base_env.get(APP_PASSWORD_ENV, ""),
        )
        port = parse_port(base_env)
    except RenderConfigError as exc:
        sys.stderr.write(f"render configuration error: {exc}\n")
        return None
    return runtime_env, port


def run_serve(base_env: Mapping[str, str]) -> int:
    prepared = _runtime_env_and_port(base_env)
    if prepared is None:
        return 1
    runtime_env, port = prepared
    command = build_uvicorn_command(port)
    os.chdir(BACKEND_ROOT)
    os.execvpe(command[0], command, runtime_env)
    return 0  # pragma: no cover - exec does not return


def run_worker(base_env: Mapping[str, str]) -> int:
    try:
        runtime_env = build_app_environment(
            base_env,
            base_env.get(OWNER_URL_ENV, ""),
            base_env.get(APP_PASSWORD_ENV, ""),
        )
    except RenderConfigError as exc:
        sys.stderr.write(f"render configuration error: {exc}\n")
        return 1
    command = [sys.executable, "-m", "pyrb.worker"]
    os.chdir(BACKEND_ROOT)
    os.execvpe(command[0], command, runtime_env)
    return 0  # pragma: no cover - exec does not return


def run_bootstrap(base_env: Mapping[str, str], bootstrap_args: Sequence[str]) -> int:
    try:
        runtime_env = build_app_environment(
            base_env,
            base_env.get(OWNER_URL_ENV, ""),
            base_env.get(APP_PASSWORD_ENV, ""),
            keep_bootstrap_password=True,
        )
    except RenderConfigError as exc:
        sys.stderr.write(f"render configuration error: {exc}\n")
        return 1
    command = [sys.executable, "-m", "pyrb.modules.iam.bootstrap", *bootstrap_args]
    os.chdir(BACKEND_ROOT)
    os.execvpe(command[0], command, runtime_env)
    return 0  # pragma: no cover - exec does not return


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in _COMMANDS:
        sys.stderr.write(
            "usage: render_entrypoint.py {migrate|serve|worker|bootstrap} [args...]\n"
        )
        return 2
    command, rest = args[0], args[1:]
    base_env = dict(os.environ)
    if command == "migrate":
        if rest:
            sys.stderr.write("migrate does not accept arguments\n")
            return 2
        return run_migrate(base_env)
    if command == "serve":
        if rest:
            sys.stderr.write("serve does not accept arguments\n")
            return 2
        return run_serve(base_env)
    if command == "worker":
        if rest:
            sys.stderr.write("worker does not accept arguments\n")
            return 2
        return run_worker(base_env)
    return run_bootstrap(base_env, rest)


if __name__ == "__main__":
    raise SystemExit(main())
