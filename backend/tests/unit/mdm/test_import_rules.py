# P2.5 pure CSV/validation/export rules. No database.
from __future__ import annotations

import pytest

from pyrb.modules.mdm.application.import_errors import (
    ImportFileInvalidError,
    ImportFileTooLargeError,
    ImportHeaderInvalidError,
)
from pyrb.modules.mdm.application.import_registry import SPECS_BY_TYPE
from pyrb.modules.mdm.application.import_rules import (
    MAX_CELL_LENGTH,
    MAX_FILE_BYTES,
    MAX_ROWS,
    fingerprint,
    normalize_file_name,
    parse_csv,
    render_csv,
    sanitize_export_cell,
    validate_headers,
    validate_row,
)

UNIT_SPEC = SPECS_BY_TYPE["unit"]
UNIT_CSV = b"code,name,dimension_code,factor_to_canonical\nMAUND,Maund,mass,37.32417216\n"


def test_parse_and_fingerprint() -> None:
    parsed = parse_csv(UNIT_CSV)
    assert parsed.headers == ("code", "name", "dimension_code", "factor_to_canonical")
    assert parsed.rows == (("MAUND", "Maund", "mass", "37.32417216"),)
    assert len(fingerprint(UNIT_CSV)) == 64
    assert fingerprint(UNIT_CSV) == fingerprint(UNIT_CSV)
    assert fingerprint(UNIT_CSV) != fingerprint(UNIT_CSV + b"\n")


def test_bom_and_crlf_are_accepted() -> None:
    raw = b"\xef\xbb\xbfcode,name,dimension_code,factor_to_canonical\r\nA,A,mass,1\r\n"
    assert parse_csv(raw).headers[0] == "code"


@pytest.mark.parametrize(
    "raw",
    [b"", b"\x00abc", b"\xff\xfeinvalid", b"code,name\n", b"a,b\n1\n"],
)
def test_malformed_files_rejected(raw: bytes) -> None:
    with pytest.raises(ImportFileInvalidError):
        parse_csv(raw)


def test_size_cap_rejected() -> None:
    with pytest.raises(ImportFileTooLargeError):
        parse_csv(b"x" * (MAX_FILE_BYTES + 1))


def test_row_cap_rejected() -> None:
    header = b"code,name,dimension_code,factor_to_canonical\n"
    body = b"A,A,mass,1\n" * (MAX_ROWS + 1)
    with pytest.raises(ImportFileInvalidError):
        parse_csv(header + body)


def test_cell_cap_rejected() -> None:
    header = b"code,name,dimension_code,factor_to_canonical\n"
    long_cell = b"x" * (MAX_CELL_LENGTH + 1)
    with pytest.raises(ImportFileInvalidError):
        parse_csv(header + b"A," + long_cell + b",mass,1\n")


def test_header_validation() -> None:
    validate_headers(UNIT_SPEC, UNIT_SPEC.headers)
    for bad in (
        ("code", "name", "dimension_code"),  # missing required
        ("code", "code", "name", "dimension_code", "factor_to_canonical"),
        ("code", "name", "dimension_code", "factor_to_canonical", "organization_id"),
        ("code", "name", "dimension_code", "factor_to_canonical", "status"),
        ("code", "name", "dimension_code", "factor_to_canonical", "bogus"),
        ("code", "name", "dimension_code", "factor_to_canonical", "Bad-Name"),
    ):
        with pytest.raises(ImportHeaderInvalidError):
            validate_headers(UNIT_SPEC, bad)


def test_row_validation_reports_actionable_issues() -> None:
    spec = UNIT_SPEC
    values, issues = validate_row(
        spec,
        ("code", "name", "dimension_code", "factor_to_canonical"),
        ("MAUND", "Maund", "mass", "37.32417216"),
    )
    assert issues == []
    assert values["factor_to_canonical"] == "37.32417216"
    _values, bad = validate_row(
        spec,
        ("code", "name", "dimension_code", "factor_to_canonical"),
        ("MAUND", "", "weight", "abc"),
    )
    fields = {issue.field for issue in bad}
    assert fields == {"name", "dimension_code", "factor_to_canonical"}
    assert all(issue.blocking for issue in bad)
    assert all(issue.suggestion for issue in bad)


def test_boolean_and_enum_normalization() -> None:
    spec = SPECS_BY_TYPE["product_attribute"]
    headers = ("code", "name", "value_type", "is_variant_defining", "options")
    values, issues = validate_row(
        spec, headers, ("process", "Processing", "ENUM", "YES", "raw|sella")
    )
    assert issues == []
    assert values["value_type"] == "enum"
    assert values["is_variant_defining"] is True
    assert values["options"] == ["raw", "sella"]
    _v, missing = validate_row(spec, headers, ("p", "P", "enum", "false", ""))
    assert any(i.field == "options" for i in missing)
    _v, extra = validate_row(spec, headers, ("p", "P", "text", "false", "raw"))
    assert any(i.field == "options" for i in extra)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("+cmd", "'+cmd"),
        ("-2", "'-2"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=1", "'\t=1"),
        ("  =1", "'  =1"),
        ("Plain", "Plain"),
        ("", ""),
        ("a=b", "a=b"),
    ],
)
def test_formula_injection_neutralized(raw: str, expected: str) -> None:
    assert sanitize_export_cell(raw) == expected


def test_render_csv_quotes_everything() -> None:
    text = render_csv(("code", "name"), [("A", "=danger")])
    assert text.startswith('"code","name"')
    assert "'=danger" in text


def test_file_name_is_metadata_only() -> None:
    assert normalize_file_name("../../etc/passwd.csv") == "passwd.csv"
    assert normalize_file_name("C:\\tmp\\parties.csv") == "parties.csv"
    with pytest.raises(ImportFileInvalidError):
        normalize_file_name("bad;name.csv")


def test_single_column_csv_is_well_formed() -> None:
    """P25-14: a one-column header plus one data row is VALID CSV. An earlier
    version of this suite expected it to be rejected; the parser was right and
    the expectation was wrong. Header-only files (no data rows) ARE rejected."""
    parsed = parse_csv(b"code\nA\n")
    assert parsed.headers == ("code",)
    assert parsed.rows == (("A",),)
    with pytest.raises(ImportFileInvalidError):
        parse_csv(b"code\n")
