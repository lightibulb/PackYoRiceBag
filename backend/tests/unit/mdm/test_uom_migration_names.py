# Local no-PG drift gate for 0027 (P21-12 lesson: AST extraction, non-vacuous).
# Also enforces the 0026 formatting lesson: NO implicit string concatenation,
# and NO binary float types in DDL.
from __future__ import annotations

import ast
import re
from pathlib import Path

from pyrb.modules.mdm.infrastructure import uom_models as models

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "alembic"
    / "versions"
    / "0027_mdm_units_of_measurement.py"
)
TABLES = (
    models.UnitOfMeasure.__table__,
    models.ProductUnit.__table__,
    models.ProductUnitConversion.__table__,
)
_INDEX_HEAD = re.compile(
    r"^CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?P<name>[a-z0-9_]+)\s+ON\s+mdm\.(?P<table>[a-z_]+)"
)
_CONSTRAINT = re.compile(r"CONSTRAINT\s+([a-z0-9_]+)")
_JUNCTION = re.compile(r'[^"]"\s*"[^"]|([A-Za-z0-9_])"\s*\n\s*"([A-Za-z0-9_])')


def _tree() -> ast.Module:
    return ast.parse(MIGRATION.read_text(encoding="utf-8"))


def _sql_strings() -> list[str]:
    out: list[str] = []
    for node in _tree().body:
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
    hits = _JUNCTION.findall(MIGRATION.read_text(encoding="utf-8"))
    assert not hits, f"adjacent string literals found: {hits[:5]}"


def test_no_binary_float_types_in_ddl() -> None:
    ddl = "\n".join(_sql_strings()).upper()
    assert "CREATE TABLE" in ddl
    for forbidden in (" FLOAT", " REAL", " DOUBLE PRECISION", "FLOAT8", "FLOAT4"):
        assert forbidden not in ddl, forbidden


def test_factor_columns_are_numeric_24_12() -> None:
    ddl = "\n".join(_sql_strings())
    assert ddl.count("NUMERIC(24,12)") == 2  # unit factor + packaging factor


def _migration_indexes() -> dict[str, tuple[str, bool, str | None]]:
    out: dict[str, tuple[str, bool, str | None]] = {}
    for stmt in _sql_strings():
        flat = _norm(stmt)
        if not flat.startswith("CREATE INDEX") and not flat.startswith("CREATE UNIQUE INDEX"):
            continue
        head = _INDEX_HEAD.match(flat)
        assert head is not None, flat
        parts = re.split(r"\bWHERE\b", flat, maxsplit=1)
        out[head["name"]] = (
            head["table"],
            head["unique"] is not None,
            _norm(parts[1]) if len(parts) == 2 else None,
        )
    assert out
    return out


def _orm_indexes() -> dict[str, tuple[str, bool, str | None]]:
    out: dict[str, tuple[str, bool, str | None]] = {}
    for table in TABLES:
        for idx in table.indexes:
            assert idx.name
            where = idx.dialect_options["postgresql"]["where"]
            out[idx.name] = (
                table.name,
                bool(idx.unique),
                None if where is None else _norm(str(where)),
            )
    assert out
    return out


def test_constraint_names_match_both_directions() -> None:
    orm = {c.name for t in TABLES for c in t.constraints if c.name}
    mig = set(_CONSTRAINT.findall("\n".join(s for s in _sql_strings() if "CREATE TABLE" in s)))
    assert orm and mig
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_definitions_match_both_directions() -> None:
    orm, mig = _orm_indexes(), _migration_indexes()
    assert set(orm) == set(mig), (
        f"ORM-only {sorted(set(orm) - set(mig))}; migration-only {sorted(set(mig) - set(orm))}"
    )
    drift = {n: (orm[n], mig[n]) for n in orm if orm[n] != mig[n]}
    assert not drift, drift


def test_no_double_prefixed_check_constraints() -> None:
    for table in TABLES:
        for constraint in table.constraints:
            if constraint.name:
                assert constraint.name.count("ck_") <= 1, constraint.name
