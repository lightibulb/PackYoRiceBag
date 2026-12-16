# R6 mitigation for P2.5 + registry integrity. AST-only; prose excluded.
from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path

from pyrb.modules.mdm.application.import_permissions import PERMISSIONS
from pyrb.modules.mdm.application.import_registry import (
    DEFERRED_ENTITY_TYPES,
    DEPENDENCY_ORDER,
    ENTITY_SPECS,
    ENTITY_TYPES,
    PROTECTED_HEADERS,
    SPECS_BY_TYPE,
)

MIGRATION = (
    Path(__file__).resolve().parents[3] / "alembic" / "versions" / "0029_mdm_import_governance.py"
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
    raise AssertionError("_PERMISSIONS literal not found in migration 0029")


def _ddl_text() -> str:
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
    assert "CREATE TABLE mdm.import_job" in text, "vacuous DDL extraction"
    return text


def test_seed_matches_runtime_catalogue_exactly() -> None:
    """The catalogue is seeded across 0029 AND 0031; compare the union."""
    combined = {c: d for _, c, d in _seed()}
    combined.update({c: d for _, c, d in _seed_0031()})
    assert combined == dict(PERMISSIONS)


def test_seed_ids_unique_v7_shaped_codes_well_formed() -> None:
    rows = _seed() + _seed_0031()
    ids = [r[0] for r in rows]
    assert len(ids) == len(set(ids)) == 7
    for identifier in ids:
        assert uuid.UUID(identifier).version == 7
    for code in (r[1] for r in rows):
        assert CODE_PATTERN.match(code), code
        assert code.startswith("mdm:")


def test_entity_catalogue_is_consistent() -> None:
    assert len(ENTITY_SPECS) == 7
    assert frozenset(SPECS_BY_TYPE) == ENTITY_TYPES
    assert set(DEPENDENCY_ORDER) == ENTITY_TYPES
    assert list(DEPENDENCY_ORDER) == [
        "unit",
        "product_category",
        "product_attribute",
        "party",
        "product",
        "product_unit",
        "product_conversion",
    ]
    assert not (ENTITY_TYPES & DEFERRED_ENTITY_TYPES)


def test_every_spec_declares_its_natural_key_and_required_fields() -> None:
    for spec in ENTITY_SPECS:
        assert spec.natural_key_field in spec.headers, spec.entity_type
        assert spec.required_headers, spec.entity_type
        assert len(spec.headers) == len(set(spec.headers))
        assert not (set(spec.headers) & PROTECTED_HEADERS), spec.entity_type


def test_party_import_requires_external_ref_for_idempotency() -> None:
    assert "external_ref" in SPECS_BY_TYPE["party"].required_headers


def test_migration_entity_vocabulary_matches_registry() -> None:
    ddl = _ddl_text()
    for entity_type in ENTITY_TYPES:
        assert f"'{entity_type}'" in ddl, entity_type


def test_migration_has_no_runtime_catalogue_or_id_imports() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert "import_permissions import" not in text
    assert "import_registry import" not in text
    assert "from pyrb.platform.ids import" not in text


def test_no_file_content_or_secret_columns_introduced() -> None:
    ddl = _ddl_text().lower()
    for forbidden in ("file_content", "raw_file", "password", "secret", "token"):
        assert forbidden not in ddl, forbidden


MIGRATION_0031 = (
    Path(__file__).resolve().parents[3]
    / "alembic"
    / "versions"
    / "0031_mdm_retention_capability_and_row_reference.py"
)


def _seed_0031() -> tuple[tuple[str, str, str], ...]:
    for node in ast.parse(MIGRATION_0031.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_PERMISSIONS"
            and node.value is not None
        ):
            value = ast.literal_eval(node.value)
            assert isinstance(value, tuple)
            return value
    raise AssertionError("_PERMISSIONS literal not found in migration 0031")
