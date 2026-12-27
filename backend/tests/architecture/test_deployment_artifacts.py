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
    assert "backend/requirements.lock" in dockerfile
    assert "scripts/purge_import_payloads.py" in dockerfile
    assert "USER pyrb" in dockerfile
    assert "useradd" in dockerfile
    assert "CMD" in dockerfile and '"--workers", "1"' in dockerfile
    assert "PASSWORD=" not in dockerfile
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".env" in dockerignore
    assert "backend/tests" in dockerignore


def test_deployment_guide_has_exact_d11_operator_verification() -> None:
    guide = (ROOT / "docs" / "guides" / "deployment.md").read_text(encoding="utf-8")
    assert "deployment artifacts complete; live HTTPS verification pending" in guide
    assert "python scripts/verify_ingress_limit.py --base-url https://" in guide
    assert "INGRESS_VERIFIED" in guide
    assert "D11 remains OPEN" in guide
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
