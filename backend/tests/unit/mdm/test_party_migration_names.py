# F7 (re-audited): local, no-PostgreSQL drift gate for migration 0025.
#
# DEFECT FOUND BY LOCAL RUN (P21-12): the first version anchored "CREATE INDEX"
# to line start. In the migration the index DDL lives inside Python string
# literals, so every statement is preceded by indentation and a quote; the
# anchored regex matched NOTHING and the gate reported 13 phantom "ORM-only"
# indexes while the migration side was silently empty.
#
# Extraction now reads the _INDEXES tuple and the CREATE TABLE constants through
# the AST (same technique as the frozen permission-seed test), so it cannot depend
# on source formatting. It compares table, uniqueness and partial predicate too,
# and is proven non-vacuous: an extractor that finds nothing fails loudly.
from __future__ import annotations

import ast
import re
from pathlib import Path

from pyrb.modules.mdm.infrastructure import models

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0025_mdm_party_master_data.py"
)
TABLES = (
    models.Party.__table__,
    models.PartyRole.__table__,
    models.PartyContact.__table__,
    models.PartyAddress.__table__,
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
            assert isinstance(value, tuple), "_INDEXES must be a literal tuple"
            return tuple(value)
    raise AssertionError("_INDEXES literal not found in migration 0025")


def _table_sql() -> str:
    chunks: list[str] = []
    for node in _tree().body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and "CREATE TABLE" in node.value.value
        ):
            chunks.append(node.value.value)
    assert chunks, "no CREATE TABLE constants found in migration 0025"
    return "\n".join(chunks)


def _normalize(sql: str) -> str:
    return " ".join(sql.split())


def _migration_indexes() -> dict[str, tuple[str, bool, str | None]]:
    out: dict[str, tuple[str, bool, str | None]] = {}
    for stmt in _index_statements():
        flat = _normalize(stmt)
        head = _INDEX_HEAD.match(flat)
        assert head is not None, f"unparsed index statement: {stmt!r}"
        parts = re.split(r"\bWHERE\b", flat, maxsplit=1)
        where = _normalize(parts[1]) if len(parts) == 2 else None
        out[head["name"]] = (head["table"], head["unique"] is not None, where)
    assert out, "index extraction produced NOTHING (vacuous gate)"
    return out


def _orm_indexes() -> dict[str, tuple[str, bool, str | None]]:
    out: dict[str, tuple[str, bool, str | None]] = {}
    for table in TABLES:
        for idx in table.indexes:
            assert idx.name, f"unnamed index on {table.name}"
            where = idx.dialect_options["postgresql"]["where"]
            out[idx.name] = (
                table.name,
                bool(idx.unique),
                None if where is None else _normalize(str(where)),
            )
    assert out, "ORM index extraction produced NOTHING"
    return out


def _migration_constraints() -> set[str]:
    found = set(_CONSTRAINT.findall(_table_sql()))
    assert found, "constraint extraction produced NOTHING (vacuous gate)"
    return found


def _orm_constraints() -> set[str]:
    names: set[str] = set()
    for table in TABLES:
        names.update(c.name for c in table.constraints if c.name)
    assert names
    return names


def test_constraint_names_match_both_directions() -> None:
    orm, mig = _orm_constraints(), _migration_constraints()
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_names_match_both_directions() -> None:
    orm, mig = set(_orm_indexes()), set(_migration_indexes())
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_index_table_uniqueness_and_predicate_match() -> None:
    """Name equality alone would miss an index built on the wrong table, a
    missing UNIQUE, or a drifted partial predicate."""
    orm, mig = _orm_indexes(), _migration_indexes()
    drift = {name: (orm[name], mig[name]) for name in orm if orm[name] != mig[name]}
    assert not drift, f"index definition drift (ORM, migration): {drift}"


def test_no_double_prefixed_check_constraints() -> None:
    for name in _orm_constraints():
        assert name.count("ck_") <= 1, name


def test_index_extractor_is_not_vacuous() -> None:
    """A guard that extracts nothing is indistinguishable from a broken guard."""
    sample = (
        "CREATE UNIQUE INDEX uq_sample ON mdm.party"
        " (organization_id, external_ref) WHERE external_ref IS NOT NULL"
    )
    head = _INDEX_HEAD.match(_normalize(sample))
    assert head is not None
    assert head["name"] == "uq_sample"
    assert head["table"] == "party"
    assert head["unique"] is not None
    assert _normalize(re.split(r"\bWHERE\b", _normalize(sample), maxsplit=1)[1]) == (
        "external_ref IS NOT NULL"
    )
