"""Batch J3: the published API contract must be typed and complete.

This is contract-SHAPE enforcement, not byte-level client drift: no generated
client exists yet, so there is no baseline to diff. When a client is added, a
regeneration diff becomes the stronger gate.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app

_VERBS = {"get", "post", "put", "patch", "delete"}


def _spec(settings: Settings) -> dict:
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        return response.json()


def test_every_success_response_is_typed(settings: Settings) -> None:
    spec = _spec(settings)
    problems: list[str] = []
    for path, methods in spec["paths"].items():
        for verb, operation in methods.items():
            if verb not in _VERBS:
                continue
            for status, response in operation.get("responses", {}).items():
                if not status.startswith("2") or status == "204":
                    continue
                content = response.get("content", {})
                schema = content.get("application/json", {}).get("schema")
                if not schema:
                    problems.append(f"{verb.upper()} {path} {status} has no typed schema")
    assert not problems, "Untyped success responses:\n" + "\n".join(problems)


def test_path_parameters_are_declared(settings: Settings) -> None:
    spec = _spec(settings)
    problems: list[str] = []
    for path, methods in spec["paths"].items():
        templated = set(re.findall(r"{(\w+)}", path))
        for verb, operation in methods.items():
            if verb not in _VERBS:
                continue
            declared = {p["name"] for p in operation.get("parameters", []) if p.get("in") == "path"}
            if not templated <= declared:
                problems.append(f"{verb.upper()} {path}: undeclared {templated - declared}")
    assert not problems, "Path parameters missing from contract:\n" + "\n".join(problems)


def test_remediation_schemas_are_published(settings: Settings) -> None:
    schemas = _spec(settings).get("components", {}).get("schemas", {})
    for name in (
        "OrganizationProvisionRequest",
        "OrganizationProvisionResponse",
        "PlatformAuditEventResponse",
    ):
        assert name in schemas, f"{name} absent from the published contract"


def test_operation_ids_are_unique(settings: Settings) -> None:
    spec = _spec(settings)
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for path, methods in spec["paths"].items():
        for verb, operation in methods.items():
            if verb not in _VERBS:
                continue
            oid = operation.get("operationId")
            if oid is None:
                continue
            if oid in seen:
                duplicates.append(f"{oid}: {seen[oid]} and {verb} {path}")
            seen[oid] = f"{verb} {path}"
    assert not duplicates, "Duplicate operationIds break client generation:\n" + "\n".join(
        duplicates
    )
