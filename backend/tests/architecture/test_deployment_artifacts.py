"""D11 deployment artifact contracts (static, no Docker/network).

These checks pin the security-relevant topology: Caddy is the sole published
ingress, the app is single-worker on the private network, proxy headers are
trusted only from Caddy's fixed IP, the ingress enforces 1 MiB, and the image
runs as non-root from the locked dependency set.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def _compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_compose_services_and_private_topology() -> None:
    compose = _compose()
    services = compose["services"]
    assert {"postgres", "migrate", "app", "worker", "caddy"} <= set(services)
    assert not services["app"].get("ports"), "app port must not be published to the host"
    assert not services["worker"].get("ports"), "worker must stay private"
    assert not services["postgres"].get("ports"), "postgres must stay private"
    caddy_ports = set(services["caddy"]["ports"])
    assert {"80:80", "443:443", "443:443/udp"} <= caddy_ports
    caddy_ip = services["caddy"]["networks"]["pyrb"]["ipv4_address"]
    network = compose["networks"]["pyrb"]["ipam"]["config"][0]["subnet"]
    assert ipaddress.ip_address(caddy_ip) in ipaddress.ip_network(network)


def test_app_command_is_single_worker_and_trusts_only_caddy_ip() -> None:
    services = _compose()["services"]
    caddy_ip = services["caddy"]["networks"]["pyrb"]["ipv4_address"]
    command = [str(part) for part in services["app"]["command"]]
    joined = " ".join(command)
    assert "--workers" in command
    assert command[command.index("--workers") + 1] == "1"
    assert "--proxy-headers" in command
    assert "--forwarded-allow-ips" in command
    assert command[command.index("--forwarded-allow-ips") + 1] == caddy_ip
    assert "127.0.0.1" not in joined, "Compose app listens on private network, not loopback"
    assert services["worker"]["command"] == ["python", "-m", "pyrb.worker"]
    healthcheck = " ".join(str(part) for part in services["app"]["healthcheck"]["test"])
    assert "/readyz" in healthcheck and "/healthz" not in healthcheck
    migrate_command = " ".join(str(part) for part in services["migrate"]["command"])
    assert "alembic upgrade head" in migrate_command
    assert "provision_ci_roles.py" in migrate_command
    for service in ("app", "worker"):
        assert "migrate" in services[service]["depends_on"]
        assert (
            services[service]["depends_on"]["migrate"]["condition"]
            == "service_completed_successfully"
        )


def test_caddy_enforces_https_body_limit_and_headers() -> None:
    caddyfile = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "{$PYRB_SITE_ADDRESS" in caddyfile
    assert "request_body {" in caddyfile
    assert "max_size 1MiB" in caddyfile
    assert "reverse_proxy app:8000" in caddyfile
    assert "Strict-Transport-Security" in caddyfile
    assert "X-Content-Type-Options" in caddyfile
    example = (ROOT / "deploy" / "Caddyfile.example").read_text(encoding="utf-8")
    assert "max_size 1MiB" in example


def test_dockerfile_is_non_root_and_uses_locked_dependencies() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "libpq5" in dockerfile
    assert "backend/requirements.prod.lock" in dockerfile
    assert "requirements.lock" not in dockerfile, "runtime image must not install dev/test tools"
    prod_lock = (ROOT / "backend" / "requirements.prod.lock").read_text(encoding="utf-8")
    for runtime_package in (
        "fastapi==",
        "uvicorn==",
        "sqlalchemy==",
        "psycopg==",
        "alembic==",
        "argon2-cffi==",
    ):
        assert runtime_package in prod_lock
    for dev_package in (
        "pytest==",
        "ruff==",
        "mypy==",
        "bandit==",
        "pip-audit==",
        "import-linter==",
        "pip-tools==",
    ):
        assert dev_package not in prod_lock
    assert "scripts/purge_import_payloads.py" in dockerfile
    assert "USER pyrb" in dockerfile
    assert "useradd" in dockerfile
    assert 'CMD ["python", "/app/scripts/render_entrypoint.py", "default"]' in dockerfile
    assert "PASSWORD=" not in dockerfile
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".env" in dockerignore
    assert "backend/tests" in dockerignore


def test_deployment_guide_has_exact_d11_operator_verification() -> None:
    guide = (ROOT / "docs" / "guides" / "deployment.md").read_text(encoding="utf-8")
    assert "deployment artifacts complete; D11 live ingress verification" in guide
    assert "VERIFIED (2026-12-30)" in guide
    assert "python scripts/verify_ingress_limit.py --base-url https://" in guide
    assert "INGRESS_VERIFIED" in guide
    assert "http_status=413 host=pyrb-web.onrender.com loopback=False" in guide
    assert "http_status=413 host=erp.example.com loopback=False" in guide
    assert "PYRB_BOOTSTRAP_PASSWORD" in guide
    assert "interactive TTY" in guide
    backup = (ROOT / "docs" / "guides" / "backup-recovery.md").read_text(encoding="utf-8")
    assert "pg_dump" in backup and "pg_restore" in backup
    assert "RPO" in backup and "RTO" in backup
    assert "NOT YET REHEARSED" in backup
    compose = _compose()
    assert "pg_stat_statements" in " ".join(compose["services"]["postgres"]["command"])
    assert any(
        "docker-entrypoint-initdb.d" in str(item)
        for item in compose["services"]["postgres"]["volumes"]
    )
    assert "backup-recovery.md" in guide
    assert "Scheduled D10/D1 retention" in guide
    assert "Monitoring and observability" in guide


def test_deployment_config_references_all_required_env_example_keys() -> None:
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    keys = {
        line.split("=", 1)[0].strip()
        for line in env_example.splitlines()
        if line.strip() and not line.lstrip().startswith("#") and "=" in line
    }
    assert {
        "PYRB_SITE_ADDRESS",
        "POSTGRES_OWNER_PASSWORD",
        "PYRB_APP_PASSWORD",
        "PYRB_REPORT_PASSWORD",
    } <= keys
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    referenced = set(re.findall(r"\$\{([A-Z0-9_]+)", compose))
    required = {
        "PYRB_SITE_ADDRESS",
        "POSTGRES_OWNER_PASSWORD",
        "PYRB_APP_PASSWORD",
        "PYRB_REPORT_PASSWORD",
    }
    assert required <= referenced
    assert required <= keys
    stripped_caddy = "\n".join(
        line
        for line in (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    assert stripped_caddy.count("{") == stripped_caddy.count("}")
    assert re.search(r"request_body\s*\{\s*max_size\s+1MiB\s*\}", stripped_caddy)
    assert re.search(r"reverse_proxy\s+app:8000", stripped_caddy)
    assert "\n    request_body {" in stripped_caddy or "request_body {" in stripped_caddy


def test_ci_validates_compose_dockerfile_and_caddy_configuration() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "docker compose --env-file .env.example config --quiet" in workflow
    assert "docker build -t pyrb:ci ." in workflow
    assert "caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile" in workflow


def _render() -> dict:
    return yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))


def _render_service(blueprint: dict, name: str) -> dict:
    matches = [service for service in blueprint["services"] if service["name"] == name]
    assert len(matches) == 1, f"expected exactly one Render service named {name}"
    return matches[0]


def _render_env(service: dict, key: str) -> dict:
    matches = [entry for entry in service.get("envVars", []) if entry.get("key") == key]
    assert len(matches) == 1, f"expected exactly one env var {key} on {service['name']}"
    return matches[0]


def _render_env_keys(service: dict) -> set[str]:
    return {str(entry["key"]) for entry in service.get("envVars", []) if "key" in entry}


def test_render_blueprint_is_additive_private_and_production_guarded() -> None:
    blueprint = _render()
    assert (ROOT / "docker-compose.yml").is_file(), "Compose remains the primary target"
    assert len(blueprint["databases"]) == 1
    database = blueprint["databases"][0]
    assert database["name"] == "pyrb-postgres"
    assert database["databaseName"] == "pyrb"
    assert database["user"] == "pyrb_owner"
    assert database["postgresMajorVersion"] == "17"
    assert database["plan"] != "free"
    assert database["ipAllowList"] == [], "Render Postgres must be private-only"
    region = database["region"]

    groups = {group["name"]: group for group in blueprint["envVarGroups"]}
    secrets = groups["pyrb-secrets"]
    by_key = {entry["key"]: entry for entry in secrets["envVars"]}
    assert set(by_key) == {"PYRB_APP_PASSWORD", "PYRB_REPORT_PASSWORD"}
    for entry in by_key.values():
        assert entry.get("generateValue") is True
        assert "value" not in entry, "role passwords must not be committed in render.yaml"

    services = {service["name"]: service for service in blueprint["services"]}
    assert {name: service["type"] for name, service in services.items()} == {
        "pyrb-web": "web",
        "pyrb-api": "pserv",
        "pyrb-worker": "worker",
    }
    for service in services.values():
        assert service["runtime"] == "docker"
        assert service["plan"] != "free"
        assert service["region"] == region, "all services must share the DB region"
        assert service["numInstances"] == 1

    web = services["pyrb-web"]
    assert web["dockerfilePath"] == "./deploy/Dockerfile.caddy"
    assert web["dockerContext"] == "."
    assert web["dockerCommand"] == (
        "caddy run --config /etc/caddy/render.Caddyfile --adapter caddyfile"
    )
    assert web["healthCheckPath"] == "/healthz"
    assert web["autoDeployTrigger"] == "checksPass"
    assert _render_env_keys(web) == {"PYRB_API_UPSTREAM"}
    upstream = _render_env(web, "PYRB_API_UPSTREAM")
    assert upstream["fromService"] == {
        "name": "pyrb-api",
        "type": "pserv",
        "property": "hostport",
    }

    production_env = {
        "PYRB_APP__ENVIRONMENT": "production",
        "PYRB_APP__DOCS_ENABLED": "false",
        "PYRB_SECURITY__COOKIE_SECURE": "true",
        "PYRB_LOGGING__FORMAT": "json",
    }
    for name, command in (
        ("pyrb-api", "python /app/scripts/render_entrypoint.py serve"),
        ("pyrb-worker", "python /app/scripts/render_entrypoint.py worker"),
    ):
        service = services[name]
        assert service["dockerfilePath"] == "./Dockerfile"
        assert service["dockerContext"] == "."
        assert service["dockerCommand"] == command
        assert service["autoDeployTrigger"] == "checksPass"
        assert {"fromGroup": "pyrb-secrets"} in service["envVars"]
        owner = _render_env(service, "PYRB_RENDER_OWNER_URL")
        assert owner["fromDatabase"] == {
            "name": "pyrb-postgres",
            "property": "connectionString",
        }
        keys = _render_env_keys(service)
        assert "PYRB_DATABASE__URL" not in keys, (
            "the entrypoint must derive the least-privilege URL at runtime"
        )
        for key, value in production_env.items():
            assert _render_env(service, key)["value"] == value

    api = services["pyrb-api"]
    assert api["preDeployCommand"] == "python /app/scripts/render_entrypoint.py migrate"
    assert "preDeployCommand" not in services["pyrb-worker"]
    assert "healthCheckPath" not in api, "private services use Render TCP health only"


def test_render_caddyfile_enforces_ingress_and_overwrites_forwarding_headers() -> None:
    raw = (ROOT / "deploy" / "render" / "Caddyfile").read_text(encoding="utf-8")
    stripped = "\n".join(line for line in raw.splitlines() if not line.lstrip().startswith("#"))
    assert stripped.count("{") == stripped.count("}")
    assert "auto_https off" in stripped
    assert ":{$PORT:10000}" in stripped
    assert "request_body {" in stripped
    assert "max_size 1MiB" in stripped
    assert "reverse_proxy http://{$PYRB_API_UPSTREAM}" in stripped
    assert "path /api/* /healthz /readyz" in stripped
    assert "try_files {path} /index.html" in stripped
    assert "CF-Connecting-IP" in stripped
    assert '"" {remote_host}' in stripped
    assert "header_up X-Forwarded-For {pyrb_client_ip}" in stripped
    assert "header_up X-Real-IP {pyrb_client_ip}" in stripped
    assert "header_up X-Forwarded-Proto https" in stripped
    assert "header_up X-Forwarded-Host {host}" in stripped
    for removed in (
        "-Forwarded",
        "-CF-Connecting-IP",
        "-True-Client-IP",
        "-X-Client-IP",
    ):
        assert f"header_up {removed}" in stripped
    for header in (
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "Referrer-Policy",
        "-Server",
    ):
        assert header in stripped

    dockerfile_caddy = (ROOT / "deploy" / "Dockerfile.caddy").read_text(encoding="utf-8")
    assert "deploy/render/Caddyfile" in dockerfile_caddy
    assert "/etc/caddy/render.Caddyfile" in dockerfile_caddy
    assert "deploy/caddy-entrypoint.sh" in dockerfile_caddy
    assert 'CMD ["/usr/local/bin/caddy-entrypoint.sh"]' in dockerfile_caddy
    caddy_entrypoint = (ROOT / "deploy" / "caddy-entrypoint.sh").read_text(encoding="utf-8")
    assert "RENDER:-" in caddy_entrypoint and "PYRB_API_UPSTREAM:-" in caddy_entrypoint
    assert "exec caddy run --config /etc/caddy/render.Caddyfile" in caddy_entrypoint
    assert "exec caddy run --config /etc/caddy/Caddyfile" in caddy_entrypoint
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "scripts/render_entrypoint.py" in dockerfile
    assert "/app/scripts/render_entrypoint.py" in dockerfile
    assert "--shell /bin/sh" in dockerfile
    assert "mkdir -p /app/.ssh" in dockerfile
    assert "chmod 0700 /app/.ssh" in dockerfile


def test_ci_repeats_idempotent_role_provisioning() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert workflow.count("python scripts/provision_ci_roles.py") >= 2


def test_free_retention_workflow_is_scheduled_and_records_heartbeat() -> None:
    workflow = (ROOT / ".github" / "workflows" / "retention.yml").read_text(encoding="utf-8")
    assert 'cron: "15 3 * * *"' in workflow
    assert "workflow_dispatch:" in workflow
    assert "permissions:\n  contents: read" in workflow
    assert "scripts/run_scheduled_retention.py" in workflow
    for secret_name in (
        "secrets.PYRB_ORGANIZATION_ID",
        "secrets.PYRB_LOGIN",
        "secrets.PYRB_PASSWORD",
    ):
        assert secret_name in workflow
    assert "https://pyrb-web.onrender.com" in workflow
    script = (ROOT / "scripts" / "run_scheduled_retention.py").read_text(encoding="utf-8")
    assert "/api/v1/operations/heartbeat" in script
    assert "PYRB_PASSWORD" in script
    assert "PASSWORD=" not in workflow


def test_render_guide_documents_bootstrap_security_and_d11_gate() -> None:
    guide = (ROOT / "docs" / "guides" / "deployment.md").read_text(encoding="utf-8")
    for expected in (
        "Render (additional deployment target)",
        "render.yaml",
        "deploy/render/Caddyfile",
        "scripts/render_entrypoint.py migrate",
        "scripts/render_entrypoint.py serve",
        "scripts/render_entrypoint.py bootstrap",
        "python /app/scripts/render_entrypoint.py default",
        "DATABASE_URL",
        "deploy/caddy-entrypoint.sh",
        "CF-Connecting-IP",
        "ipAllowList: []",
        "CREATEROLE",
        "pg_stat_statements",
        "python scripts/verify_ingress_limit.py --base-url https://<render-domain>",
        "D11 live ingress verification",
        "VERIFIED (2026-12-30)",
    ):
        assert expected in guide, f"deployment guide missing Render fact: {expected}"
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "PYRB_API_UPSTREAM=pyrb-api:10000" in workflow
    assert "caddy validate --config /etc/caddy/render.Caddyfile --adapter caddyfile" in workflow


def test_operational_assurance_assets_and_timers_are_wired() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "scripts/record_ops_heartbeat.py" in dockerfile
    for name in (
        "pyrb-backup.service",
        "pyrb-backup.timer",
        "pyrb-retention.service",
        "pyrb-retention.timer",
        "pyrb-ingress-verify.service",
        "pyrb-ingress-verify.timer",
    ):
        assert (ROOT / "deploy" / "systemd" / name).is_file(), name
    retention = (ROOT / "deploy" / "systemd" / "pyrb-retention.timer").read_text(encoding="utf-8")
    backup = (ROOT / "deploy" / "systemd" / "pyrb-backup.timer").read_text(encoding="utf-8")
    ingress = (ROOT / "deploy" / "systemd" / "pyrb-ingress-verify.timer").read_text(
        encoding="utf-8"
    )
    assert "03:15" in retention and "Persistent=true" in retention
    assert "02:15" in backup and "Persistent=true" in backup
    assert "04:15" in ingress and "Persistent=true" in ingress
    for script_name, kind in (
        ("run-retention.sh", "retention"),
        ("run-backup.sh", "backup"),
        ("run-ingress-verify.sh", "ingress"),
    ):
        script = (ROOT / "deploy" / "systemd" / script_name).read_text(encoding="utf-8")
        assert "record_ops_heartbeat.py" in script
        assert f"--kind {kind}" in script
        assert "PYRB_PASSWORD=" not in script
        assert "POSTGRES_OWNER_PASSWORD=" not in script
