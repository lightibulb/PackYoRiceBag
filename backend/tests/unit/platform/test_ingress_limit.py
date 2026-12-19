"""Ingress body-limit probe classification (D11 anti-false-positive)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "verify_ingress_limit.py"


def _script() -> Any:
    spec = importlib.util.spec_from_file_location("verify_ingress_limit", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ingress_413_without_app_code_verifies() -> None:
    code, diagnostic = _script().classify_response(
        status=413, body="request body too large", host="erp.example.com", scheme="https"
    )
    assert code == 0
    assert "INGRESS_VERIFIED" in diagnostic


def test_application_413_is_not_ingress_evidence() -> None:
    code, diagnostic = _script().classify_response(
        status=413,
        body='{"code":"platform.request_body_too_large"}',
        host="erp.example.com",
        scheme="https",
    )
    assert code == 2
    assert "APPLICATION" in diagnostic


def test_legacy_application_422_is_not_ingress_evidence() -> None:
    code, diagnostic = _script().classify_response(
        status=422,
        body='{"code":"platform.request_body_too_large"}',
        host="erp.example.com",
        scheme="https",
    )
    assert code == 2
    assert "APPLICATION" in diagnostic


def test_loopback_or_non_413_is_not_proven() -> None:
    module = _script()
    code, diagnostic = module.classify_response(
        status=413, body="too large", host="localhost", scheme="http"
    )
    assert code == 2 and "LOOPBACK" in diagnostic
    code, diagnostic = module.classify_response(
        status=204, body="", host="erp.example.com", scheme="https"
    )
    assert code == 2 and "no size gate" in diagnostic
