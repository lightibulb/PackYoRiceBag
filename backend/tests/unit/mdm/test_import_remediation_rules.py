# Phase 2 remediation: F2 validation parity, F7 natural keys, F8 formula safety.
# Pure; no database.
#
# P2R-11: full-width formula prefixes are INTENTIONAL test inputs. They are
# constructed with chr() so the SOURCE stays ASCII (ruff RUF001/RUF002) while the
# RUNTIME value is the genuine full-width character. Coverage is unchanged.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.import_registry import SPECS_BY_TYPE
from pyrb.modules.mdm.application.import_rules import (
    natural_key_token,
    render_csv,
    sanitize_export_cell,
    validate_row,
)

UNIT = SPECS_BY_TYPE["unit"]
UNIT_HEADERS = ("code", "name", "dimension_code", "factor_to_canonical")
ATTR = SPECS_BY_TYPE["product_attribute"]
PARTY = SPECS_BY_TYPE["party"]

_FW_EQUALS = chr(0xFF1D)
_FW_PLUS = chr(0xFF0B)
_FW_MINUS = chr(0xFF0D)
_FW_AT = chr(0xFF20)
_NBSP = chr(0x00A0)


def _unit(code="MAUND", name="Maund", dim="mass", factor="37.32417216"):
    return validate_row(UNIT, UNIT_HEADERS, (code, name, dim, factor))


def test_f2_code_is_normalized_not_raw_text() -> None:
    values, issues = _unit(code="  maund  ")
    assert issues == []
    assert values["code"] == "MAUND"


@pytest.mark.parametrize("bad", ["has space", "bad#code", "-lead", "x" * 21])
def test_f2_invalid_codes_are_blocking(bad: str) -> None:
    _values, issues = _unit(code=bad)
    assert any(i.blocking and i.field == "code" for i in issues)


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "1e-13", "1000000000000"])
def test_f2_factor_business_rules_match_the_domain(bad: str) -> None:
    _values, issues = _unit(factor=bad)
    assert any(i.blocking and i.field == "factor_to_canonical" for i in issues)


def test_f2_reserved_uom_code_rejected_at_preview() -> None:
    _values, issues = _unit(code="KG")
    assert any(i.code == "reserved_code" for i in issues)


def test_f2_valid_record_still_accepted() -> None:
    values, issues = _unit()
    assert issues == []
    assert values["factor_to_canonical"] == "37.32417216"


def test_f2_party_registration_combination_enforced() -> None:
    headers = ("party_type", "display_name", "external_ref", "registration_number")
    _v, issues = validate_row(PARTY, headers, ("individual", "Ali", "P-1", "REG-1"))
    assert any(i.field == "registration_number" and i.blocking for i in issues)
    _v, ok = validate_row(PARTY, headers, ("organization", "Ali Ltd", "P-2", "REG-1"))
    assert ok == []


def test_f2_attribute_range_order_enforced() -> None:
    headers = ("code", "name", "value_type", "min_value", "max_value")
    _v, issues = validate_row(ATTR, headers, ("broken", "Broken", "decimal", "10", "1"))
    assert any(i.blocking for i in issues)
    _v, ok = validate_row(ATTR, headers, ("broken", "Broken", "decimal", "0", "100"))
    assert ok == []


def test_f7_natural_keys_are_entity_specific_and_normalized() -> None:
    a, _ = _unit(code="maund")
    b, _ = _unit(code=" MAUND ")
    assert natural_key_token(UNIT, a) == natural_key_token(UNIT, b)
    pu = SPECS_BY_TYPE["product_unit"]
    v1, _ = validate_row(pu, ("product_code", "unit_code"), ("rice", "kg"))
    v2, _ = validate_row(pu, ("product_code", "unit_code"), ("RICE", "KG"))
    assert natural_key_token(pu, v1) == natural_key_token(pu, v2)
    v3, _ = validate_row(pu, ("product_code", "unit_code"), ("RICE", "G"))
    assert natural_key_token(pu, v1) != natural_key_token(pu, v3)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("+cmd", "'+cmd"),
        ("-2", "'-2"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=1", "'\t=1"),
        ("\r=1", "'\r=1"),
        ("\n=1", "'\n=1"),  # F8: previously missed
        ("  =1", "'  =1"),
        (_FW_EQUALS + "1", "'" + _FW_EQUALS + "1"),  # F8: full-width
        (_FW_PLUS + "1", "'" + _FW_PLUS + "1"),
        (_FW_MINUS + "1", "'" + _FW_MINUS + "1"),
        (_FW_AT + "x", "'" + _FW_AT + "x"),
        (_NBSP + "=1", "'" + _NBSP + "=1"),  # non-breaking space
        ("Plain", "Plain"),
        ("a=b", "a=b"),
        ("", ""),
    ],
)
def test_f8_formula_prefixes(raw: str, expected: str) -> None:
    assert sanitize_export_cell(raw) == expected


def test_f8_generated_csv_is_neutralized_not_just_the_helper() -> None:
    text = render_csv(
        ("code", "name"),
        [("A", "=1+1"), ("B", "\n=2"), ("C", _FW_EQUALS + "3")],
    )
    assert '"\'=1+1"' in text
    assert '"\'\n=2"' in text
    assert ("'" + _FW_EQUALS + "3") in text
    # Embedded delimiters and quotes survive round-trip quoting.
    assert '"a,b"' in render_csv(("v",), [("a,b",)])
    assert '"say ""hi"""' in render_csv(("v",), [('say "hi"',)])
