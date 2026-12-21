# Architecture guard: transaction ownership (P0.1 rule 22) and no print in runtime code.
from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SRC = BACKEND / "src" / "pyrb"

COMMIT_METHODS = {"commit", "begin", "rollback"}

ALLOWED_PREFIXES = (
    "platform/db/",
    "platform/audit/",
    "modules/iam/application/commands/",
    "modules/org/application/commands/",
    "modules/fiscal/application/commands/",
    "modules/config/application/commands/",
    "modules/mdm/application/commands/",
    "modules/procurement/application/commands/",
)
ALLOWED_FILES = {
    "main.py",
    "worker.py",
    # Explicit, audited CLI entry point (P0.3 D12), never auto-run.
    "modules/iam/bootstrap.py",
}


def _python_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _is_allowed(rel: str) -> bool:
    return rel in ALLOWED_FILES or rel.startswith(ALLOWED_PREFIXES)


def test_no_transaction_control_outside_allowed_locations() -> None:
    offenders: list[str] = []
    for path in _python_files():
        rel = path.relative_to(SRC).as_posix()
        if _is_allowed(rel):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in COMMIT_METHODS
            ):
                offenders.append(f"{rel}: {node.func.attr}() at line {node.lineno}")
    assert not offenders, "Transaction control outside allowed owners:\n" + "\n".join(offenders)


def test_no_print_in_runtime_code() -> None:
    offenders: list[str] = []
    for path in _python_files():
        rel = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                offenders.append(f"{rel}: print() at line {node.lineno}")
    assert not offenders, "print() is forbidden in runtime code:\n" + "\n".join(offenders)
