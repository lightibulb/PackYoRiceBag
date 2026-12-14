# Local no-PG drift gate for 0029. AST extraction, non-vacuous both directions.
from __future__ import annotations

import ast
import re
from pathlib import Path

from pyrb.modules.mdm.infrastructure import import_models as models

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0029_mdm_import_governance.py"
)
TABLES = (models.ImportJob.__table__, models.ImportRow.__table__)
_INDEX_HEAD = re.compile(
    r"^CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?P<name>[a-z0-9_]+)\s+"
    r"ON\s+mdm\.(?P<table>[a-z_]+)"
)
_CONSTRAINT = re.compile(r"CONSTRAINT\s+([a-z0-9_]+)")
_JUNCTION = re.compile(r'[^"]"\s*"[^"]|([A-Za-z0-9_])"\s*\n\s*"([A-Za-z0-9_])')


def _sql_strings() -> list[str]:
    out: list[str] = []
    for node in ast.parse(MIGRATION.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign):
            continue
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            out.append(node.value.value)
        elif isinstance(node.value, ast.Tuple):
            out.extend(
                e.value
                for e in node.value.elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            )
    assert out, "SQL extraction produced NOTHING (vacuous gate)"
    return out


def _norm(sql: str) -> str:
    return " ".join(sql.split())


def test_no_implicit_string_concatenation() -> None:
    assert not _JUNCTION.findall(MIGRATION.read_text(encoding="utf-8"))


def test_no_noqa_inside_sql_strings() -> None:
    for stmt in _sql_strings():
        assert "# noqa" not in stmt, stmt[:80]


def test_no_binary_float_types_in_ddl() -> None:
    ddl = "\n".join(_sql_strings()).upper()
    assert "CREATE TABLE" in ddl
    for forbidden in (" FLOAT", " REAL", " DOUBLE PRECISION"):
        assert forbidden not in ddl, forbidden


def test_constraint_names_match_both_directions() -> None:
    orm = {c.name for t in TABLES for c in t.constraints if c.name}
    mig = set(_CONSTRAINT.findall("\n".join(s for s in _sql_strings() if "CREATE TABLE" in s)))
    assert orm and mig
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_definitions_match_both_directions() -> None:
    orm = {
        idx.name: (table.name, bool(idx.unique))
        for table in TABLES
        for idx in table.indexes
        if idx.name
    }
    mig: dict[str, tuple[str, bool]] = {}
    for stmt in _sql_strings():
        flat = _norm(stmt)
        if not flat.startswith(("CREATE INDEX", "CREATE UNIQUE INDEX")):
            continue
        head = _INDEX_HEAD.match(flat)
        assert head is not None, flat
        mig[head["name"]] = (head["table"], head["unique"] is not None)
    assert orm and mig
    assert orm == mig, (
        f"ORM-only {sorted(set(orm) - set(mig))}; mig-only {sorted(set(mig) - set(orm))}"
    )


def test_no_double_prefixed_check_constraints() -> None:
    for table in TABLES:
        for constraint in table.constraints:
            if constraint.name:
                assert constraint.name.count("ck_") <= 1, constraint.name
