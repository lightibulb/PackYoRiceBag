# Unit tests for the platform error taxonomy and RFC 9457 problem documents.

from __future__ import annotations

from pyrb.platform.errors import (
    ConflictError,
    InfrastructureError,
    NotFoundError,
    PermissionDeniedError,
    UnexpectedError,
    ValidationFailure,
    problem_document,
)


def test_status_codes_and_machine_codes_are_stable() -> None:
    cases = [
        (ValidationFailure, 422, "validation.invalid_field"),
        (NotFoundError, 404, "platform.not_found"),
        (PermissionDeniedError, 403, "platform.forbidden"),
        (ConflictError, 409, "platform.conflict"),
        (InfrastructureError, 503, "platform.database_unavailable"),
        (UnexpectedError, 500, "platform.internal"),
    ]
    for cls, status, code in cases:
        err = cls()
        assert err.status_code == status
        assert err.code == code


def test_server_errors_never_leak_detail_to_client() -> None:
    err = InfrastructureError("secret dsn postgresql+psycopg://user:pass@host/db")
    assert err.client_detail == err.safe_detail
    assert "pass" not in err.client_detail


def test_problem_document_shape() -> None:
    doc = problem_document(status=404, title="Not Found", detail="x", code="c", instance="cid")
    assert doc["type"] == "about:blank"
    assert doc["status"] == 404
    assert doc["code"] == "c"
    assert doc["instance"] == "cid"
    assert "errors" not in doc


def test_problem_document_includes_field_errors() -> None:
    doc = problem_document(
        status=422,
        title="t",
        detail="d",
        code="c",
        errors=[{"loc": ["a"]}],
    )
    assert doc["errors"] == [{"loc": ["a"]}]
