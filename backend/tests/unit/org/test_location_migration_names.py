# Local no-PG drift gate for 0028. AST extraction, NON-VACUOUS both directions
# (P21-12 lesson). Also enforces the 0026/0027 formatting lessons.
from __future__ import annotations

import ast
import re
from pathlib import Path

from pyrb.modules.org.infrastructure import location_models as loc_models
from pyrb.modules.org.infrastructure.models import Warehouse

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0028_org_storage_locations.py"
)
_INDEX_HEAD = re.compile(
    r"^CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?P<name>[a-z0-9_]+)\s+"
    r"ON\s+org\.(?P<table>[a-z_]+)"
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
    hits = _JUNCTION.findall(MIGRATION.read_text(encoding="utf-8"))
    assert not hits, f"adjacent string literals found: {hits[:5]}"


def test_no_noqa_inside_sql_strings() -> None:
    for stmt in _sql_strings():
        assert "# noqa" not in stmt, stmt[:80]


def test_no_binary_float_types_in_ddl() -> None:
    ddl = "\n".join(_sql_strings()).upper()
    assert "CREATE TABLE" in ddl
    for forbidden in (" FLOAT", " REAL", " DOUBLE PRECISION"):
        assert forbidden not in ddl, forbidden


def test_constraint_names_match_both_directions() -> None:
    orm = {c.name for c in loc_models.StorageLocation.__table__.constraints if c.name}
    # 0028 also adds the composite-FK target unique to the P1.3 warehouse table.
    orm = orm | {"uq_warehouse_org_id"}
    mig = set(_CONSTRAINT.findall("\n".join(_sql_strings())))
    assert orm and mig
    assert orm == mig, f"ORM-only {sorted(orm - mig)}; migration-only {sorted(mig - orm)}"


def test_warehouse_composite_fk_target_declared_in_orm() -> None:
    names = {c.name for c in Warehouse.__table__.constraints if c.name}
    assert "uq_warehouse_org_id" in names


def test_index_definitions_match_both_directions() -> None:
    orm = {
        idx.name: (
            loc_models.StorageLocation.__table__.name,
            bool(idx.unique),
        )
        for idx in loc_models.StorageLocation.__table__.indexes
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
    for constraint in loc_models.StorageLocation.__table__.constraints:
        if constraint.name:
            assert constraint.name.count("ck_") <= 1, constraint.name
