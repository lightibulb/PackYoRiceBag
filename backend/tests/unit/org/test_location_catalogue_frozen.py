# R6 mitigation for P2.4: migration 0028 seed literals must equal the runtime
# permission catalogue byte-for-byte. AST-only; prose is excluded by
# construction (P22-10 / P23-10 lesson).
from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path

from pyrb.modules.org.application.location_permissions import PERMISSIONS
from pyrb.modules.org.application.location_rules import (
    LOCATION_PURPOSES,
    LOCATION_TYPES,
)

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0028_org_storage_locations.py"
)
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")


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
    raise AssertionError("_PERMISSIONS literal not found in migration 0028")


def _ddl_text() -> str:
    """Only assigned SQL string constants; the module docstring is an Expr."""
    chunks: list[str] = []
    for node in ast.parse(MIGRATION.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign):
            continue
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            chunks.append(node.value.value)
        elif isinstance(node.value, ast.Tuple):
            chunks.extend(
                e.value
                for e in node.value.elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            )
    text = "\n".join(chunks)
    assert "CREATE TABLE org.storage_location" in text, "vacuous DDL extraction"
    return text


def test_seed_matches_runtime_catalogue_exactly() -> None:
    assert {c: d for _, c, d in _seed()} == dict(PERMISSIONS)


def test_seed_ids_unique_v7_shaped_codes_well_formed() -> None:
    rows = _seed()
    ids = [r[0] for r in rows]
    assert len(ids) == len(set(ids)) == 5
    for identifier in ids:
        assert uuid.UUID(identifier).version == 7
    for code in (r[1] for r in rows):
        assert CODE_PATTERN.match(code), code
        assert code.startswith("org:")
        assert code.endswith(("read", "create", "update", "reparent", "deactivate"))


def test_migration_vocabularies_match_runtime_catalogues() -> None:
    ddl = _ddl_text()
    for value in LOCATION_TYPES:
        assert f"'{value}'" in ddl, value
    for value in LOCATION_PURPOSES:
        assert f"'{value}'" in ddl, value


def test_migration_has_no_runtime_catalogue_or_id_imports() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert "location_permissions import" not in text
    assert "location_rules import" not in text
    assert "from pyrb.platform.ids import" not in text


def test_no_inventory_or_capacity_columns_introduced() -> None:
    """Physical location only: no quantity, ownership, valuation or capacity."""
    ddl = _ddl_text().lower()
    for forbidden in (
        "quantity",
        "capacity",
        "unit_id",
        "owner_party",
        "valuation",
        "reserved",
        "lot_id",
        "stock",
    ):
        assert forbidden not in ddl, forbidden
