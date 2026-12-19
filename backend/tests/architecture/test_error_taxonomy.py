"""Batch M: the error taxonomy is a public contract, so it must be coherent.

This gate exists because a real defect shipped without one: Batch F defined a
SECOND ConfigInvalidValueError in a different module. `pytest.raises` compares
classes, so the duplicate silently broke every test asserting the original.
Uniqueness of declared machine codes catches that class of defect at authoring
time.

AST-only. Importing the error modules would pull argon2 and PostgreSQL drivers
into the fast subset, which must stay dependency-free.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "pyrb"
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_.]*$")
ALLOWED_STATUS = {400, 401, 403, 404, 409, 413, 422, 429, 500, 503}
# AppError is the taxonomy ROOT; its code is the default inherited by subclasses
# that do not declare their own. UnexpectedError deliberately restates it.
ROOT_CLASS = "AppError"


def _declarations() -> list[tuple[str, str, dict[str, object], str]]:
    out: list[tuple[str, str, dict[str, object], str]] = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            fields: dict[str, object] = {}
            for stmt in node.body:
                if not isinstance(stmt, ast.Assign):
                    continue
                for target in stmt.targets:
                    if isinstance(target, ast.Name) and isinstance(stmt.value, ast.Constant):
                        fields[target.id] = stmt.value.value
            if "code" in fields and "status_code" in fields:
                out.append((node.name, str(fields["code"]), fields, str(path.relative_to(SRC))))
    return out


def test_every_declared_error_code_is_unique() -> None:
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for name, code, _fields, where in _declarations():
        if name == ROOT_CLASS:
            continue
        if code in seen:
            duplicates.append(f"{code}: {seen[code]} and {name} ({where})")
        seen[code] = name
    assert not duplicates, "Duplicate error codes:\n" + "\n".join(duplicates)


def test_error_codes_are_well_formed() -> None:
    bad = [
        f"{name}: {code!r}"
        for name, code, _f, _w in _declarations()
        if not CODE_PATTERN.match(code)
    ]
    assert not bad, "Malformed error codes:\n" + "\n".join(bad)


def test_error_status_codes_are_in_the_approved_set() -> None:
    bad = [
        f"{name}: {fields['status_code']}"
        for name, _c, fields, _w in _declarations()
        if fields["status_code"] not in ALLOWED_STATUS
    ]
    assert not bad, "Unapproved HTTP status:\n" + "\n".join(bad)


def test_every_error_declares_a_title_and_a_safe_detail() -> None:
    bad: list[str] = []
    for name, _c, fields, _w in _declarations():
        for field in ("title", "safe_detail"):
            value = fields.get(field)
            if not isinstance(value, str) or not value.strip():
                bad.append(f"{name}.{field}")
    assert not bad, "Errors must carry client-safe text:\n" + "\n".join(bad)
