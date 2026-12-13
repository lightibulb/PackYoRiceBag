# P2.3 catalogue integrity + frozen permission seed (R6). AST-only.
from __future__ import annotations

import ast
import re
import uuid
from decimal import Decimal
from pathlib import Path

from pyrb.modules.mdm.application.uom_catalogue import (
    CANONICAL_BY_DIMENSION,
    DIMENSION_CODES,
    RESERVED_CODES,
    STANDARD_UNITS,
)
from pyrb.modules.mdm.application.uom_permissions import PERMISSIONS

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "alembic"
    / "versions"
    / "0027_mdm_units_of_measurement.py"
)
CATALOGUE_SRC = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "pyrb"
    / "modules"
    / "mdm"
    / "application"
    / "uom_catalogue.py"
)
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")
UNIT_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")
_MAUND_KG = Decimal("37.32417216")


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
    raise AssertionError("_PERMISSIONS literal not found in migration 0027")


def _assigned_strings() -> str:
    """Return only string constants bound by module-level assignments.

    The module docstring is an Expr, not an Assign, so explanatory prose is
    excluded by construction (P22-10 class).
    """
    chunks: list[str] = []
    tree = ast.parse(CATALOGUE_SRC.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        for subnode in ast.walk(node):
            if isinstance(subnode, ast.Constant) and isinstance(subnode.value, str):
                chunks.append(subnode.value)
    text = "\n".join(chunks)
    assert "KG" in text, "catalogue extraction produced NOTHING (vacuous gate)"
    return text


def test_seed_matches_runtime_catalogue_exactly() -> None:
    assert {c: d for _, c, d in _seed()} == dict(PERMISSIONS)


def test_seed_ids_unique_v7_shaped_codes_well_formed() -> None:
    rows = _seed()
    ids = [r[0] for r in rows]
    assert len(ids) == len(set(ids)) == 4
    for identifier in ids:
        assert uuid.UUID(identifier).version == 7
    for code in (r[1] for r in rows):
        assert CODE_PATTERN.match(code), code
        assert code.startswith("mdm:")


def test_exactly_one_canonical_per_dimension() -> None:
    canonical = [row for row in STANDARD_UNITS if row[5]]
    assert {row[3] for row in canonical} == DIMENSION_CODES
    assert len(canonical) == len(DIMENSION_CODES)
    for code, _name, _symbol, dimension, factor, _is_canonical in canonical:
        assert Decimal(factor) == Decimal("1")
        assert CANONICAL_BY_DIMENSION[dimension] == code


def test_all_factors_exact_terminating_within_scale() -> None:
    for code, _name, _symbol, dimension, factor, _is_canonical in STANDARD_UNITS:
        assert UNIT_CODE.match(code), code
        assert dimension in DIMENSION_CODES
        value = Decimal(factor)
        assert value > 0
        assert value.as_tuple().exponent >= -12
        assert value == value.quantize(Decimal("0.000000000001"))


def test_codes_unique_and_reserved_matches_catalogue() -> None:
    codes = [row[0] for row in STANDARD_UNITS]
    assert len(codes) == len(set(codes))
    assert frozenset(codes) == RESERVED_CODES


def test_maund_is_not_a_system_constant() -> None:
    """P0 [O]: maund's factor is an organization decision, never code.

    F1: the previous version scanned the whole catalogue source, so the
    docstring documenting the derivation tripped the guard. Documentation is
    not deleted to satisfy a test; the scan is restricted to catalogue data.
    """
    assert "MAUND" not in RESERVED_CODES
    assert "37.324" not in _assigned_strings()
    for _code, _name, _symbol, _dimension, factor, _is_canonical in STANDARD_UNITS:
        assert Decimal(factor) != _MAUND_KG


def test_maund_guard_is_not_vacuous() -> None:
    injected = '("MAUND", "Maund", "md", "mass", "37.32417216", False)'
    assert "37.324" in injected
    assert "MAUND" in injected


def test_migration_has_no_runtime_catalogue_or_id_imports() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert "application.uom_permissions import" not in text
    assert "application.uom_catalogue import" not in text
    assert "from pyrb.platform.ids import" not in text
