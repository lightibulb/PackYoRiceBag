# Architecture guard: transaction ownership and no print in runtime code.

from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SRC = BACKEND / "src" / "pyrb"

COMMIT_METHODS = {"commit", "begin", "rollback"}
ALLOWED_FILES = {
    SRC / "platform" / "db" / "session.py",
    SRC / "main.py",
}


def _python_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_no_transaction_control_outside_allowed_locations() -> None:
    offenders: list[str] = []
    for path in _python_files():
        if path in ALLOWED_FILES:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in COMMIT_METHODS
            ):
                #                if node.func.attr in COMMIT_METHODS:
                offenders.append(f"{path}: {node.func.attr}() at line {node.lineno}")
    assert not offenders, (
        "Transaction control must live only in command handlers/platform:\n" + "\n".join(offenders)
    )


def test_no_print_in_runtime_code() -> None:
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                #                if node.func.id == "print":
                offenders.append(f"{path}: print() at line {node.lineno}")
    assert not offenders, "print() is forbidden in runtime code, use logging:\n" + "\n".join(
        offenders
    )
