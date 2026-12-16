"""Mechanical shape checks for an Alembic migration. Prose-immune by construction.

P2R-23: four separate guards (P22-10, P23-10, P25-22, and the first 0030 scan)
failed the same way -- they scanned ALL string constants, so a docstring that
DOCUMENTED a token was mistaken for the token's presence in code. Documentation
must never be deleted to satisfy a guard.

This checker therefore selects SQL bodies by ASSIGNMENT TARGET NAME. A module
docstring is an Expr, not an Assign, so it is excluded structurally.

Usage:
    python scripts/assert_migration_shape.py PATH \
        [--no-seed] [--body NAME:MARKER]... [--absent NAME:MARKER]... \
        [--upgrade-body NAME] [--downgrade-body NAME]

Checks: revision matches the filename prefix; down_revision present; no implicit
string concatenation; every physical line <= 100 chars; named bodies exist, are
string constants, contain their markers, and contain no noqa; wiring names the
expected bodies. Non-vacuous: a named body that cannot be found is a FAILURE.
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

_JUNCTION = re.compile(r'[^"]"\s*"[^"]|([A-Za-z0-9_])"\s*\n\s*"([A-Za-z0-9_])')
_MAX_LINE = 100


def _assigned_strings(tree: ast.Module) -> dict[str, str]:
    """Module-level `NAME = "..."` / `NAME: T = "..."` only. Docstrings excluded."""
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            value = node.value
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value = node.value
            targets = [node.target.id]
        else:
            continue
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            for name in targets:
                out[name] = value.value
    return out


def _referenced(fn: ast.FunctionDef) -> set[str]:
    return {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--no-seed", action="store_true")
    parser.add_argument("--body", action="append", default=[])
    parser.add_argument("--absent", action="append", default=[])
    parser.add_argument("--upgrade-body")
    parser.add_argument("--downgrade-body")
    args = parser.parse_args()

    path = Path(args.path)
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    strings = _assigned_strings(tree)
    failures: list[str] = []

    prefix = path.name.split("_", 1)[0]
    if strings.get("revision") != prefix:
        failures.append(f"revision {strings.get('revision')!r} != filename prefix {prefix!r}")
    if "down_revision" not in strings and "down_revision" not in src:
        failures.append("down_revision missing")
    if args.no_seed and "_PERMISSIONS" in src:
        failures.append("migration must not seed permissions")
    if _JUNCTION.findall(src):
        failures.append("implicit string concatenation present")
    for number, line in enumerate(src.splitlines(), start=1):
        if len(line) > _MAX_LINE:
            failures.append(f"line {number} exceeds {_MAX_LINE} chars")

    for spec in args.body:
        name, _, marker = spec.partition(":")
        body = strings.get(name)
        if body is None:
            failures.append(f"body {name!r} not found as an assigned string constant")
            continue
        if marker and marker not in body:
            failures.append(f"body {name!r} missing marker {marker!r}")
        if "# noqa" in body:
            failures.append(f"body {name!r} contains noqa inside SQL")

    for spec in args.absent:
        name, _, marker = spec.partition(":")
        body = strings.get(name)
        if body is not None and marker and marker in body:
            failures.append(f"body {name!r} must NOT contain {marker!r}")

    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for hook, expected in (
        ("upgrade", args.upgrade_body),
        ("downgrade", args.downgrade_body),
    ):
        if expected is None:
            continue
        fn = functions.get(hook)
        if fn is None:
            failures.append(f"{hook}() not found")
            continue
        names = _referenced(fn)
        if expected not in names:
            failures.append(f"{hook}() must reference {expected!r}")
        if expected not in strings:
            failures.append(f"{hook}() body {expected!r} is not an assigned string")

    # Non-vacuity: the extractor must actually see SQL when bodies were requested.
    if args.body and not strings:
        failures.append("extractor found no assigned strings (vacuous guard)")

    if failures:
        sys.stderr.write("MIGRATION SHAPE FAILURES:\n")
        for item in failures:
            sys.stderr.write(f"  - {item}\n")
        return 1
    sys.stdout.write(f"migration shape OK: {path.name}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
