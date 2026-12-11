# R6 mitigation for P2.2: migration 0026 seed literals must equal the runtime
# product permission catalogue byte-for-byte. AST-only; no alembic import.
#
# DEFECT FOUND BY LOCAL RUN (P22-10): the UoM guard scanned the WHOLE migration
# file, so the docstring sentence "P2.3 owns UoM" matched the forbidden token
# "uom". Documentation must not be deleted to satisfy a guard. The scan is now
# restricted to the actual DDL (CREATE TABLE constants + _INDEXES) and to the
# ORM column names, and is proven non-vacuous in both directions.
from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path

from pyrb.modules.mdm.application.product_permissions import PERMISSIONS
from pyrb.modules.mdm.infrastructure import product_models

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0026_mdm_product_catalogue.py"
)
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")
_FORBIDDEN_UNIT_TOKENS = (
    "unit_id",
    "base_unit",
    "uom",
    "maund",
    "quintal",
    "conversion_factor",
)
_TABLES = (
    product_models.ProductCategory.__table__,
    product_models.Product.__table__,
    product_models.ProductAttribute.__table__,
    product_models.ProductVariant.__table__,
    product_models.ProductVariantAttribute.__table__,
)


def _seed() -> tuple[tuple[str, str, str], ...]:
    for node in ast.parse(MIGRATION.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_PERMISSIONS"
            and node.value is not None
        ):
            value = ast.literal_eval(node.value)
            assert isinstance(value, tuple)
            return value
    raise AssertionError("_PERMISSIONS literal not found in migration 0026")


def _ddl_text() -> str:
    """Only SQL string constants: CREATE TABLE blocks and the _INDEXES tuple.

    The module docstring is an Expr, not an Assign, so prose is excluded by
    construction. Permission descriptions are tuples of tuples, not strings.
    """
    chunks: list[str] = []
    for node in ast.parse(MIGRATION.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign):
            continue
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            chunks.append(node.value.value)
        elif isinstance(node.value, ast.Tuple):
            chunks.extend(
                elt.value
                for elt in node.value.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            )
    text = "\n".join(chunks).lower()
    assert "create table" in text, "DDL extraction produced NOTHING (vacuous gate)"
    assert "create index" in text, "index DDL extraction produced NOTHING"
    return text


def test_seed_matches_runtime_catalogue_exactly() -> None:
    assert {c: d for _, c, d in _seed()} == dict(PERMISSIONS)


def test_seed_ids_are_unique_v7_shaped_and_codes_well_formed() -> None:
    rows = _seed()
    ids = [r[0] for r in rows]
    assert len(ids) == len(set(ids)) == 7
    for identifier in ids:
        assert uuid.UUID(identifier).version == 7
    for code in (r[1] for r in rows):
        assert CODE_PATTERN.match(code), code
        assert code.startswith("mdm:")


def test_migration_has_no_runtime_catalogue_or_id_imports() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert "application.product_permissions import" not in text
    assert "from pyrb.platform.ids import" not in text


def test_no_unit_of_measurement_column_in_ddl() -> None:
    """P2.3 owns UoM. Scan the SCHEMA, not the prose that explains the deferral."""
    ddl = _ddl_text()
    for token in _FORBIDDEN_UNIT_TOKENS:
        assert token not in ddl, token


def test_no_unit_of_measurement_column_in_orm() -> None:
    columns = {c.name for table in _TABLES for c in table.columns}
    assert columns, "ORM column extraction produced NOTHING"
    for token in ("unit", "uom", "maund", "quintal", "conversion"):
        offenders = sorted(name for name in columns if token in name)
        assert not offenders, f"{token}: {offenders}"


def test_unit_detectors_are_not_vacuous() -> None:
    """A guard that cannot detect a real unit column is a broken guard."""
    injected = "create table mdm.product (base_unit_id uuid not null)"
    assert any(token in injected for token in _FORBIDDEN_UNIT_TOKENS)
    assert "unit" in "base_unit_id"
    # Prose exclusion is deliberate: the deferral note must NOT be scanned.
    assert "operator note" not in _ddl_text()
