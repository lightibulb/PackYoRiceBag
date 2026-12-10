"""Batch M: audit action identifiers have ONE source of truth.

Found by this audit: config declared `config.value.updated` and
`config.value.reset` as module-local literals, so the central catalogue was not
actually authoritative. They now live in the catalogue and the module names are
aliases.

AST-only, no runtime imports.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "pyrb"
CATALOGUE = SRC / "platform" / "audit" / "catalogue.py"
ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_.]*$")


def _catalogue_actions() -> set[str]:
    values: set[str] = set()
    for node in ast.parse(CATALOGUE.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and "." in node.value.value
        ):
            values.add(node.value.value)
    return values


def test_catalogue_action_values_are_unique_and_well_formed() -> None:
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for node in ast.parse(CATALOGUE.read_text(encoding="utf-8")).body:
        if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
            continue
        if not (isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
            continue
        value = node.value.value
        if "." not in value:
            continue
        assert ACTION_PATTERN.match(value), f"malformed action {value!r}"
        if value in seen:
            duplicates.append(f"{value}: {seen[value]} and {node.target.id}")
        seen[value] = node.target.id
    assert not duplicates, "Duplicate audit actions:\n" + "\n".join(duplicates)


def test_no_module_declares_an_action_outside_the_catalogue() -> None:
    known = _catalogue_actions()
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if path == CATALOGUE:
            continue
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.Assign):
                continue
            if not isinstance(node.value, ast.Constant):
                continue
            value = node.value.value
            if not isinstance(value, str) or "." not in value:
                continue
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if any(n.startswith("ACTION_") for n in names) and value not in known:
                offenders.append(f"{path.relative_to(SRC)}: {value}")
    assert not offenders, "Audit actions must be declared in the catalogue:\n" + "\n".join(
        offenders
    )


def test_no_inline_action_string_is_passed_to_the_recorder() -> None:
    known = _catalogue_actions()
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg != "action":
                    continue
                if isinstance(keyword.value, ast.Constant):
                    value = keyword.value.value
                    if isinstance(value, str) and value not in known:
                        offenders.append(f"{path.relative_to(SRC)}:{node.lineno} {value!r}")
    assert not offenders, "Inline audit action strings:\n" + "\n".join(offenders)
