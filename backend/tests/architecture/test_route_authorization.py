"""Batch M: every route must declare its authorization, or be explicitly public.

An endpoint that is public by accident is a defect. An endpoint that is public by
decision must be written down. This gate forces that distinction.

AST-only, no runtime imports.
"""

from __future__ import annotations

import ast
from pathlib import Path

MODULES = Path(__file__).resolve().parents[2] / "src" / "pyrb" / "modules"
PLATFORM_WEB = Path(__file__).resolve().parents[2] / "src" / "pyrb" / "platform" / "web"

# Deliberately unauthenticated. Each entry states WHY.
PUBLIC = {
    "login": "credential entry point; rate-limited",
    "logout": "must succeed with an expired session",
    "liveness": "process health, no dependency",
    "readiness": "dependency health, exposes no data",
    "list_keys": "registered key NAMES only, never values (P1R-L9, owner decision)",
}
GUARDS = {
    "require_authenticated",
    "require_permission",
    "require_any_permission",
    "require_platform_permission",
    "require_login_rate_limit",
}


def _route_functions(path: Path) -> list[ast.FunctionDef]:
    out: list[ast.FunctionDef] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            call = decorator if isinstance(decorator, ast.Call) else None
            func = call.func if call else decorator
            if isinstance(func, ast.Attribute) and func.attr in {
                "get",
                "post",
                "put",
                "patch",
                "delete",
            }:
                out.append(node)
                break
    return out


def _guard_names(node: ast.FunctionDef) -> set[str]:
    found: set[str] = set()
    for arg in [*node.args.args, *node.args.kwonlyargs]:
        annotation = arg.annotation
        if annotation is None:
            continue
        for sub in ast.walk(annotation):
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Name)
                and sub.func.id in GUARDS
            ):
                found.add(sub.func.id)
            if isinstance(sub, ast.Name) and sub.id in GUARDS:
                found.add(sub.id)
    for decorator in node.decorator_list:
        for sub in ast.walk(decorator):
            if isinstance(sub, ast.Name) and sub.id in GUARDS:
                found.add(sub.id)
    return found


def test_every_route_is_guarded_or_explicitly_public() -> None:
    offenders: list[str] = []
    for path in sorted([*MODULES.rglob("api/*.py"), *PLATFORM_WEB.glob("health.py")]):
        for node in _route_functions(path):
            if node.name in PUBLIC:
                continue
            if not _guard_names(node):
                offenders.append(f"{path.name}:{node.lineno} {node.name}")
    assert not offenders, "Routes with no authorization dependency:\n" + "\n".join(offenders)


def test_public_allowlist_has_no_dead_entries() -> None:
    live: set[str] = set()
    for path in sorted([*MODULES.rglob("api/*.py"), *PLATFORM_WEB.glob("health.py")]):
        live.update(n.name for n in _route_functions(path))
    dead = sorted(set(PUBLIC) - live)
    assert not dead, f"Public allowlist names routes that no longer exist: {dead}"
