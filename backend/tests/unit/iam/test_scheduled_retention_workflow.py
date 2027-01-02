"""Unit tests for the free scheduled retention workflow script (no network)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "run_scheduled_retention.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_scheduled_retention", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def retention_script() -> ModuleType:
    return _load_script()


def test_successful_retention_records_heartbeat_without_printing_secrets(
    retention_script: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    calls: list[tuple[str, dict | None, dict[str, str]]] = []

    def fake_post(opener, url, payload, headers):
        calls.append((url, payload, headers))
        if url.endswith("/api/v1/auth/login"):
            return 200, json.dumps({"csrf_token": "csrf-token"})
        if "/api/v1/mdm/imports/purge-payloads" in url:
            return 200, json.dumps(
                {
                    "older_than_days": 30,
                    "abandonment_window_days": 90,
                    "purged_count": 2,
                    "abandoned_jobs_expired": 1,
                    "abandoned_rows_cleared": 3,
                }
            )
        if url.split("?")[0].endswith("/api/v1/operations/heartbeat"):
            return 201, json.dumps({"event_id": "evt-1"})
        raise AssertionError(f"unexpected call {url}")

    monkeypatch.setattr(retention_script, "_post", fake_post)
    rc = retention_script.run(
        object(),
        base="https://pyrb.example",
        login="retention@example.com",
        password="super-secret-password",
        org_id="00000000-0000-7000-8000-000000000001",
        older_than_days=30,
    )
    assert rc == 0
    assert [url.split("?")[0] for url, _, _ in calls] == [
        "https://pyrb.example/api/v1/auth/login",
        "https://pyrb.example/api/v1/mdm/imports/purge-payloads",
        "https://pyrb.example/api/v1/operations/heartbeat",
    ]
    assert calls[2][0] == (
        "https://pyrb.example/api/v1/operations/heartbeat?"
        "org_id=00000000-0000-7000-8000-000000000001"
    )
    assert calls[1][2]["x-csrf-token"] == "csrf-token"
    heartbeat_payload = calls[2][1]
    assert heartbeat_payload is not None
    assert heartbeat_payload["kind"] == "retention"
    assert heartbeat_payload["outcome"] == "success"
    assert "purged=2" in str(heartbeat_payload["detail"])
    assert "expired=1" in str(heartbeat_payload["detail"])
    captured = capsys.readouterr()
    assert "super-secret-password" not in captured.out
    assert "csrf-token" not in captured.out
    assert "retention_ok" in captured.out
    assert "heartbeat_recorded kind=retention outcome=success" in captured.out


def test_failed_retention_records_failed_heartbeat_and_returns_nonzero(
    retention_script: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    calls: list[tuple[str, dict | None]] = []

    def fake_post(opener, url, payload, headers):
        calls.append((url, payload))
        if url.endswith("/api/v1/auth/login"):
            return 200, json.dumps({"csrf_token": "csrf-token"})
        if "/api/v1/mdm/imports/purge-payloads" in url:
            return 500, "internal error with secret-ish body"
        if url.split("?")[0].endswith("/api/v1/operations/heartbeat"):
            return 201, json.dumps({"event_id": "evt-2"})
        raise AssertionError(f"unexpected call {url}")

    monkeypatch.setattr(retention_script, "_post", fake_post)
    rc = retention_script.run(
        object(),
        base="https://pyrb.example",
        login="retention@example.com",
        password="super-secret-password",
        org_id="00000000-0000-7000-8000-000000000002",
        older_than_days=30,
    )
    assert rc == 1
    assert calls[-1][0] == (
        "https://pyrb.example/api/v1/operations/heartbeat?"
        "org_id=00000000-0000-7000-8000-000000000002"
    )
    heartbeat_payload = calls[-1][1]
    assert heartbeat_payload is not None
    assert heartbeat_payload["outcome"] == "failed"
    captured = capsys.readouterr()
    assert "retention_failed http_status=500" in captured.err
    assert "super-secret-password" not in captured.out + captured.err
    assert "secret-ish body" not in captured.out + captured.err


def test_login_failure_does_not_invent_heartbeat(
    retention_script: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    calls: list[str] = []

    def fake_post(opener, url, payload, headers):
        calls.append(url)
        return 401, "no"

    monkeypatch.setattr(retention_script, "_post", fake_post)
    rc = retention_script.run(
        object(),
        base="https://pyrb.example",
        login="bad@example.com",
        password="super-secret-password",
        org_id="00000000-0000-7000-8000-000000000003",
        older_than_days=30,
    )
    assert rc == 1
    assert calls == ["https://pyrb.example/api/v1/auth/login"]
    captured = capsys.readouterr()
    assert "retention_failed reason=login http_status=401" in captured.err
    assert "heartbeat_recorded" not in captured.out
    assert "super-secret-password" not in captured.out + captured.err


def test_redirects_are_refused(retention_script: ModuleType) -> None:
    handler = retention_script._NoRedirect()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example") is None
