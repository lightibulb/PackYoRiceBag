"""Batch I / ADR-026 boundary enforcement. AST-only, no runtime imports.

import-linter forbidden contracts follow TRANSITIVE chains, so a facade that
legitimately re-exports a submodule would trip a naive facade-only contract.
This test inspects DIRECT imports, which is the rule that matters: a foreign
module may name only the owning module's public facades.

Allowed cross-module targets:
    pyrb.modules.<other>          application/domain contract facade
    pyrb.modules.<other>.api      HTTP wiring facade

Tests are exempt: white-box tests may reach internals deliberately.

Nothing here imports runtime code. Architecture tests must run without optional
runtime dependencies (argon2, psycopg) installed, matching test_commit_ownership
and test_suite_layout.
"""

from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
MODULES = BACKEND / "src" / "pyrb" / "modules"
PREFIX = "pyrb.modules."
OWNERS = ("iam", "org", "fiscal", "config", "mdm", "procurement", "inventory")


def _owner(path: Path) -> str:
    return path.relative_to(MODULES).parts[0]


def _targets(tree: ast.AST) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith(PREFIX):
            out.append((node.module, node.lineno))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(PREFIX):
                    out.append((alias.name, node.lineno))
    return out


def _string_constant(path: Path, name: str) -> str:
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    raise AssertionError(f"{path.name}: {name} is not a module-level string constant")


def _declared_all(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            continue
        for element in getattr(node.value, "elts", []):
            if isinstance(element, ast.Constant) and isinstance(element.value, str):
                names.add(element.value)
    return names


def test_cross_module_imports_use_facades_only() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("*.py")):
        owner = _owner(path)
        for target, lineno in _targets(ast.parse(path.read_text(encoding="utf-8"))):
            parts = target[len(PREFIX) :].split(".")
            if parts[0] == owner:
                continue
            if len(parts) == 1 or (len(parts) == 2 and parts[1] == "api"):
                continue
            offenders.append(f"{path.relative_to(MODULES)}:{lineno} imports {target}")
    assert not offenders, "Cross-module internals imported (ADR-026):\n" + "\n".join(offenders)


def test_no_cross_module_infrastructure_imports() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("*.py")):
        owner = _owner(path)
        for target, lineno in _targets(ast.parse(path.read_text(encoding="utf-8"))):
            parts = target[len(PREFIX) :].split(".")
            if parts[0] != owner and "infrastructure" in parts:
                offenders.append(f"{path.relative_to(MODULES)}:{lineno} -> {target}")
    assert not offenders, "Foreign schema access (ADR-005):\n" + "\n".join(offenders)


def test_api_layer_never_imports_infrastructure() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("api/*.py")):
        for target, lineno in _targets(ast.parse(path.read_text(encoding="utf-8"))):
            if ".infrastructure" in target:
                offenders.append(f"{path.relative_to(MODULES)}:{lineno} -> {target}")
    assert not offenders, "api imported infrastructure:\n" + "\n".join(offenders)


def test_every_module_declares_a_facade() -> None:
    for owner in OWNERS:
        names = _declared_all(MODULES / owner / "__init__.py")
        assert names, f"{owner} facade declares no __all__"
        api_names = _declared_all(MODULES / owner / "api" / "__init__.py")
        assert api_names, f"{owner}.api facade declares no __all__"


def test_bootstrap_and_provisioning_share_one_role_name() -> None:
    provisioning = _string_constant(
        MODULES / "iam" / "application" / "provisioning.py", "ORG_ADMIN_ROLE"
    )
    bootstrap = _string_constant(MODULES / "iam" / "bootstrap.py", "SYSTEM_ADMIN_ROLE")
    assert provisioning == bootstrap, (
        f"org_admin role name drifted: provisioning={provisioning!r} bootstrap={bootstrap!r}"
    )
