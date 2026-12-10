"""Batch M: audit action identifiers have ONE source of truth.

Found by this audit: config declared `config.value.updated` and
`config.value.reset` as module-local literals, so the central catalogue was not
actually authoritative. They now live in the catalogue and the module names are
aliases.

SCOPING NOTE. The first version of this guard inspected EVERY `action=` keyword
in the tree and flagged `argparse.add_argument(..., action="store_true")`. That
was a false positive: argparse's `action` has nothing to do with audit. The
detector is now restricted to the calls that actually carry an audit action,
and a self-check proves it still catches a real inline action.

AST-only, no runtime imports.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "pyrb"
CATALOGUE = SRC / "platform" / "audit" / "catalogue.py"
ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_.]*$")
SPEC_CALLS = frozenset({"AuditEventSpec", "user_action_spec"})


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


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _inline_actions(tree: ast.AST, known: set[str]) -> list[tuple[int, str]]:
    """Uncatalogued literal actions passed to an audit spec builder."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in SPEC_CALLS:
            continue
        for keyword in node.keywords:
            if keyword.arg != "action":
                continue
            value = keyword.value
            if (
                isinstance(value, ast.Constant)
                and isinstance(value.value, str)
                and value.value not in known
            ):
                found.append((node.lineno, value.value))
    return found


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
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Constant):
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
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for lineno, value in _inline_actions(tree, known):
            offenders.append(f"{path.relative_to(SRC)}:{lineno} {value!r}")
    assert not offenders, "Inline audit action strings:\n" + "\n".join(offenders)


def test_inline_action_detector_is_not_vacuous() -> None:
    """A guard that detects nothing is indistinguishable from a broken guard."""
    known = _catalogue_actions()

    bad = ast.parse('user_action_spec(action="not.in.catalogue")\n')
    assert _inline_actions(bad, known) == [(1, "not.in.catalogue")]

    aliased = ast.parse("user_action_spec(action=CONFIG_VALUE_UPDATED)\n")
    assert _inline_actions(aliased, known) == []

    attribute_form = ast.parse('_audit_context.AuditEventSpec(action="also.not.in.catalogue")\n')
    assert _inline_actions(attribute_form, known) == [(1, "also.not.in.catalogue")]

    argparse_false_positive = ast.parse(
        'parser.add_argument("--platform-admin", action="store_true")\n'
    )
    assert _inline_actions(argparse_false_positive, known) == []
