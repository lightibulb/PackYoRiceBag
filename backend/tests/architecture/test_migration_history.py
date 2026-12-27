# Batch H5: single linear history, no duplicate revisions, no edited merged seeds.
from __future__ import annotations

import ast
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"
MODULES = BACKEND / "src" / "pyrb" / "modules"
_REV = re.compile(r'^revision: str = "([^"]+)"', re.MULTILINE)
_DOWN = re.compile(r'^down_revision: str \| None = (None|"[^"]+")', re.MULTILINE)


def _revisions() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for path in sorted(VERSIONS.glob("0*.py")):
        text = path.read_text(encoding="utf-8")
        rev = _REV.search(text)
        down = _DOWN.search(text)
        assert rev, f"{path.name}: no revision"
        assert down, f"{path.name}: no down_revision"
        raw = down.group(1)
        out[rev.group(1)] = None if raw == "None" else raw.strip('"')
    return out


def test_revisions_are_unique() -> None:
    paths = sorted(VERSIONS.glob("0*.py"))
    revs = [_REV.search(p.read_text(encoding="utf-8")).group(1) for p in paths]
    assert len(revs) == len(set(revs))


def test_history_is_a_single_linear_chain() -> None:
    revs = _revisions()
    roots = [r for r, d in revs.items() if d is None]
    assert len(roots) == 1, f"expected one root, got {roots}"
    downs = [d for d in revs.values() if d is not None]
    assert len(downs) == len(set(downs)), "branching history: duplicate down_revision"
    for d in downs:
        assert d in revs, f"dangling down_revision {d}"
    # Walk from root to head; every revision must be reachable exactly once.
    chain = [roots[0]]
    children = {d: r for r, d in revs.items() if d is not None}
    while chain[-1] in children:
        chain.append(children[chain[-1]])
    assert set(chain) == set(revs), "unreachable revisions exist"


def test_merged_seed_migrations_keep_frozen_literals() -> None:
    """0004 and 0010+ must not import the runtime catalogue or id generator."""
    for name in (
        "0004",
        "0010",
        "0012",
        "0014",
        "0015",
        "0017",
        "0018",
        "0019",
        "0025",
        "0026",
        "0027",
        "0028",
        "0029",
        "0031",
        "0033",
        "0036",
        "0037",
        "0038",
        "0039",
        "0040",
        "0041",
        "0042",
        "0043",
        "0044",
        "0045",
        "0046",
        "0047",
        "0048",
        "0049",
        "0050",
        "0051",
        "0052",
    ):
        matches = list(VERSIONS.glob(f"{name}_*.py"))
        assert matches, f"missing revision {name}"
        text = matches[0].read_text(encoding="utf-8")
        assert "application.permissions import" not in text, name
        assert "from pyrb.platform.ids import" not in text, name


def test_alembic_env_imports_every_module_model_file() -> None:
    tree = ast.parse((BACKEND / "alembic" / "env.py").read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                if node.module.startswith("pyrb.modules"):
                    imported.add(f"{node.module}.{alias.name}")
    expected: set[str] = set()
    for path in sorted(MODULES.glob("*/infrastructure/*models.py")):
        module = path.relative_to(BACKEND / "src").with_suffix("")
        expected.add(".".join(module.parts))
    assert expected, "no model modules found"
    missing = expected - imported
    assert not missing, f"alembic/env.py omitted model imports: {sorted(missing)}"


def test_quality_inspection_active_index_matches_migration_0040() -> None:
    from pyrb.modules.procurement.infrastructure.quality_models import QualityInspection

    index = next(
        item
        for item in QualityInspection.__table__.indexes
        if item.name == "uq_quality_inspection_one_active_ticket"
    )
    where = str(index.dialect_options["postgresql"]["where"])
    assert "evaluated" not in where
    assert "pending_review" not in where
    assert "'draft','sampling','ready_for_evaluation'" in where


def test_0003_runtime_catalogue_dependency_is_declared() -> None:
    """R6 residual: 0003 is merged and MUST NOT be edited. The frozen-catalogue
    contract test is the mitigation; this pins that the dependency still exists
    so nobody 'fixes' history silently."""
    text = next(VERSIONS.glob("0003_*.py")).read_text(encoding="utf-8")
    assert "from pyrb.modules.iam.application.permissions import CATALOGUE" in text
