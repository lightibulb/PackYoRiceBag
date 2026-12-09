"""Batch K: HTTP-reachable failures must carry stable domain codes.

Two distinct rules, deliberately separated:

1. LookupError is banned EVERYWHERE in runtime modules. A missing resource is a
   domain condition with a stable code (org.branch_not_found), never a builtin.
   This was the actual Batch K defect.

2. Bare ValueError / KeyError are banned in application/commands/** and api/**,
   because those paths translate directly into HTTP responses.

Registration and constructor guards elsewhere (config registry duplicate keys,
pre-close validator re-registration, TokenBucket argument bounds) legitimately
raise ValueError: they signal a PROGRAMMER error at wiring time, not a client
condition. Rewriting them as AppError would misreport a server misconfiguration
as a 4xx, so they are intentionally out of scope.
"""

from __future__ import annotations

import ast
from pathlib import Path

MODULES = Path(__file__).resolve().parents[2] / "src" / "pyrb" / "modules"
BUILTIN_GUARDS = {"ValueError", "KeyError", "TypeError"}


def _raised_names(tree: ast.AST) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Raise):
            continue
        exc = node.exc
        target = exc.func if isinstance(exc, ast.Call) else exc
        if isinstance(target, ast.Name):
            out.append((target.id, node.lineno))
    return out


def test_no_route_module_uses_httpexception() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("api/*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Name) and node.id == "HTTPException":
                offenders.append(f"{path.relative_to(MODULES)}:{node.lineno}")
            if isinstance(node, ast.Attribute) and node.attr == "HTTPException":
                offenders.append(f"{path.relative_to(MODULES)}:{node.lineno}")
    assert not offenders, "Routes must not mint generic HTTP errors:\n" + "\n".join(offenders)


def test_no_runtime_module_raises_bare_lookuperror() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("*.py")):
        for name, lineno in _raised_names(ast.parse(path.read_text(encoding="utf-8"))):
            if name == "LookupError":
                offenders.append(f"{path.relative_to(MODULES)}:{lineno}")
    assert not offenders, "Missing resources need a coded domain error:\n" + "\n".join(offenders)


def test_commands_and_api_raise_only_coded_errors() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("*.py")):
        parts = path.relative_to(MODULES).parts
        if "commands" not in parts and "api" not in parts:
            continue
        for name, lineno in _raised_names(ast.parse(path.read_text(encoding="utf-8"))):
            if name in BUILTIN_GUARDS:
                offenders.append(f"{path.relative_to(MODULES)}:{lineno} raises {name}")
    assert not offenders, "HTTP-reachable paths must raise AppError:\n" + "\n".join(offenders)
