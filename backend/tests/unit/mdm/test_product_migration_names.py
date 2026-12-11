# Local, no-PostgreSQL drift gate for migration 0026. Extraction is AST-based and
# proven NON-VACUOUS (P21-12 lesson: a gate that extracts nothing looks like drift).
from __future__ import annotations

import ast
import re
from pathlib import Path

from pyrb.modules.mdm.infrastructure import product_models as models

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0026_mdm_product_catalogue.py"
)
TABLES = (
    models.ProductCategory.__table__,
    models.Product.__table__,
    models.ProductAttribute.__table__,
    models.ProductVariant.__table__,
    models.ProductVariantAttribute.__table__,
)
_INDEX_HEAD = re.compile(
    r"^CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?P<name>[a-z0-9_]+)\s+"
    r"ON\s+mdm\.(?P<table>[a-z_]+)"
)
_CONSTRAINT = re.compile(r"CONSTRAINT\s+([a-z0-9_]+)")


def _tree() -> ast.Module:
    return ast.parse(MIGRATION.read_text(encoding="utf-8"))


def _index_statements() -> tuple[str, ...]:
    for node in _tree().body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "_INDEXES" for t in node.targets
        ):
            value = ast.literal_eval(node.value)
            assert isinstance(value, tuple)
            return tuple(value)
    raise AssertionError("_INDEXES literal not found in migration 0026")


def _table_sql() -> str:
    chunks = [
        node.value.value
        for node in _tree().body
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        and "CREATE TABLE" in node.value.value
    ]
    assert chunks, "no CREATE TABLE constants found"
    return "\n".join(chunks)


def _norm(sql: str) -> str:
    return " ".join(sql.split())


def _migration_indexes() -> dict[str, tuple[str, bool, str | None]]:
    out: dict[str, tuple[str, bool, str | None]] = {}
    for stmt in _index_statements():
        flat = _norm(stmt)
        head = _INDEX_HEAD.match(flat)
        assert head is not None, f"unparsed index statement: {stmt!r}"
        parts = re.split(r"\bWHERE\b", flat, maxsplit=1)
        out[head["name"]] = (
            head["table"],
            head["unique"] is not None,
            _norm(parts[1]) if len(parts) == 2 else None,
        )
    assert out, "index extraction produced NOTHING (vacuous gate)"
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
    mig = set(_CONSTRAINT.findall(_table_sql()))
    assert orm and mig
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_names_match_both_directions() -> None:
    orm, mig = set(_orm_indexes()), set(_migration_indexes())
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_table_uniqueness_and_predicate_match() -> None:
    orm, mig = _orm_indexes(), _migration_indexes()
    drift = {n: (orm[n], mig[n]) for n in orm if orm[n] != mig[n]}
    assert not drift, f"index definition drift (ORM, migration): {drift}"


def test_no_double_prefixed_check_constraints() -> None:
    for table in TABLES:
        for constraint in table.constraints:
            if constraint.name:
                assert constraint.name.count("ck_") <= 1, constraint.name


def test_index_extractor_is_not_vacuous() -> None:
    sample = (
        "CREATE UNIQUE INDEX uq_sample ON mdm.product"
        " (organization_id, external_ref) WHERE external_ref IS NOT NULL"
    )
    head = _INDEX_HEAD.match(_norm(sample))
    assert head is not None
    assert head["name"] == "uq_sample" and head["table"] == "product"
    assert head["unique"] is not None
