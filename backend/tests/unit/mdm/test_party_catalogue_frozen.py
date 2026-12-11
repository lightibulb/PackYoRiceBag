# R6 mitigation for P2.1: migration 0025 seed literals must equal the runtime
# mdm permission catalogue byte-for-byte. AST-only; no alembic import.
from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path

from pyrb.modules.mdm.application.permissions import PERMISSIONS

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0025_mdm_party_master_data.py"
)
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")


def _seed() -> tuple[tuple[str, str, str], ...]:
    tree = ast.parse(MIGRATION.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_PERMISSIONS"
            and node.value is not None
        ):
            value = ast.literal_eval(node.value)
            assert isinstance(value, tuple)
            return value
    raise AssertionError("_PERMISSIONS literal not found in migration 0025")


def test_seed_matches_runtime_catalogue_exactly() -> None:
    seed = {code: description for _, code, description in _seed()}
    runtime = dict(PERMISSIONS)
    assert seed == runtime


def test_seed_ids_are_unique_v7_shaped_and_codes_well_formed() -> None:
    rows = _seed()
    ids = [row[0] for row in rows]
    assert len(ids) == len(set(ids)) == 8
    for identifier in ids:
        assert uuid.UUID(identifier).version == 7
    codes = [row[1] for row in rows]
    assert len(codes) == len(set(codes))
    for code in codes:
        assert CODE_PATTERN.match(code), code
        assert code.startswith("mdm:")


def test_migration_has_no_runtime_catalogue_or_id_imports() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert "application.permissions import" not in text
    assert "from pyrb.platform.ids import" not in text


def test_role_catalogue_literals_present_in_migration() -> None:
    from pyrb.modules.mdm.application.rules import ROLE_CODES

    text = MIGRATION.read_text(encoding="utf-8")
    for code in ROLE_CODES:
        assert f"'{code}'" in text, code
