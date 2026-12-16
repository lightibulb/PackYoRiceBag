"""Pure CSV, validation and export-safety rules (P2.5, remediated).

F2: preview and execution run THIS function over the SAME raw cells. Domain
rules are not re-implemented here: the existing pure validators from uom_rules,
product_rules and the party rules are called and their AppError failures are
translated into RowIssue. That is what makes preview and execution agree.

F7: natural keys are entity-specific and normalized before comparison, so a
duplicate inside one file is knowable at preview time.

F8: export neutralization uses NFKC plus full whitespace stripping so LF and
full-width Unicode prefixes are covered. Stored values are never altered.

P2R-13: domain validators are bound with functools.partial, NOT with defaulted
lambdas. mypy cannot infer parameter types for a lambda passed where a zero-arg
Callable is expected ("Cannot infer type of lambda").

Limits are enforced BEFORE parsing work. Uploaded files are never written to disk.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final

from pyrb.modules.mdm.application import product_rules, uom_rules
from pyrb.modules.mdm.application import rules as party_rules
from pyrb.modules.mdm.application.import_errors import (
    ImportFileInvalidError,
    ImportFileTooLargeError,
    ImportHeaderInvalidError,
)
from pyrb.modules.mdm.application.import_registry import (
    KIND_BOOL,
    KIND_CODE,
    KIND_CODE_LIST,
    KIND_DECIMAL,
    KIND_ENUM,
    KIND_REF,
    KIND_TEXT,
    PROTECTED_HEADERS,
    EntitySpec,
)
from pyrb.modules.mdm.application.product_errors import ProductInvalidError
from pyrb.modules.mdm.application.uom_catalogue import RESERVED_CODES
from pyrb.platform.errors import AppError

MAX_FILE_BYTES: Final = 1_048_576  # 1 MiB
MAX_ROWS: Final = 1000
MAX_COLUMNS: Final = 32
MAX_CELL_LENGTH: Final = 2000
MAX_DETAIL_LENGTH: Final = 500

_BOOL_TRUE: Final = frozenset({"true", "1", "yes", "y"})
_BOOL_FALSE: Final = frozenset({"false", "0", "no", "n"})
# Detection set AFTER NFKC normalization (full-width forms fold to ASCII).
_FORMULA_CHARS: Final = frozenset("=+-@\t\r\n")
_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,254}$")
# Fields whose decimal must be STRICTLY POSITIVE (conversion factors).
_POSITIVE_DECIMAL_FIELDS: Final = frozenset({"factor_to_canonical", "factor"})
# Attribute codes are lowercase identifiers; every other code is uppercase.
_LOWERCASE_CODE_ENTITIES: Final = frozenset({"product_attribute"})


@dataclass(frozen=True)
class RowIssue:
    field: str
    code: str
    message: str
    suggestion: str
    blocking: bool


@dataclass(frozen=True)
class ParsedCsv:
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


def fingerprint(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def normalize_file_name(value: Any) -> str:
    """Display metadata ONLY. Never used as a filesystem path."""
    if not isinstance(value, str):
        raise ImportFileInvalidError("file_name must be a string.")
    base = value.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not base or not _FILE_NAME.match(base):
        raise ImportFileInvalidError("file_name contains unsupported characters.")
    return base


def parse_csv(raw: bytes) -> ParsedCsv:
    if not raw:
        raise ImportFileInvalidError("The file is empty.")
    if len(raw) > MAX_FILE_BYTES:
        raise ImportFileTooLargeError()
    if b"\x00" in raw:
        raise ImportFileInvalidError("The file contains NUL bytes.")
    try:
        text_value = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileInvalidError("The file must be UTF-8 encoded.") from exc
    try:
        reader = csv.reader(io.StringIO(text_value, newline=""), strict=True)
        table = [tuple(row) for row in reader]
    except csv.Error as exc:
        raise ImportFileInvalidError("The CSV is malformed.") from exc
    if not table:
        raise ImportFileInvalidError("The file has no header row.")
    headers = tuple(cell.strip().lower() for cell in table[0])
    if len(headers) > MAX_COLUMNS:
        raise ImportHeaderInvalidError("Too many columns.")
    body = [row for row in table[1:] if any(cell.strip() for cell in row)]
    if not body:
        raise ImportFileInvalidError("The file has no data rows.")
    if len(body) > MAX_ROWS:
        raise ImportFileInvalidError("Too many data rows.")
    for index, row in enumerate(body, start=2):
        if len(row) != len(headers):
            raise ImportFileInvalidError(
                f"Row {index} has {len(row)} cells but the header has {len(headers)}."
            )
        for cell in row:
            if len(cell) > MAX_CELL_LENGTH:
                raise ImportFileInvalidError(
                    f"Row {index} has a cell longer than {MAX_CELL_LENGTH} characters."
                )
    return ParsedCsv(headers=headers, rows=tuple(body))


def validate_headers(spec: EntitySpec, headers: tuple[str, ...]) -> None:
    if not headers:
        raise ImportHeaderInvalidError("The header row is empty.")
    seen: set[str] = set()
    for header in headers:
        if not header or not _SNAKE.match(header):
            raise ImportHeaderInvalidError(f"Invalid column name: {header!r}.")
        if header in PROTECTED_HEADERS:
            raise ImportHeaderInvalidError(f"Column {header!r} is protected.")
        if header in seen:
            raise ImportHeaderInvalidError(f"Duplicate column {header!r}.")
        seen.add(header)
        if header not in spec.headers:
            raise ImportHeaderInvalidError(f"Unknown column {header!r}.")
    missing = [name for name in spec.required_headers if name not in seen]
    if missing:
        raise ImportHeaderInvalidError(f"Missing required columns: {missing}.")


def _domain_call(
    field: str, issues: list[RowIssue], suggestion: str, fn: Callable[[], Any]
) -> Any | None:
    """Run an EXISTING domain validator; translate AppError into a RowIssue."""
    try:
        return fn()
    except AppError as exc:
        issues.append(RowIssue(field, "domain_invalid", exc.safe_detail, suggestion, True))
        return None


def natural_key_parts(spec: EntitySpec, values: dict[str, Any]) -> tuple[str, ...]:
    """Entity-specific identity, using the ACTUAL domain uniqueness semantics."""
    kind = spec.entity_type
    if kind == "product_unit":
        return (
            str(values.get("product_code", "")).strip().upper(),
            str(values.get("unit_code", "")).strip().upper(),
        )
    if kind == "product_conversion":
        return (
            str(values.get("product_code", "")).strip().upper(),
            str(values.get("from_unit_code", "")).strip().upper(),
            str(values.get("to_unit_code", "")).strip().upper(),
        )
    raw = str(values.get(spec.natural_key_field, "")).strip()
    if kind == "party":
        return (raw,)  # external_ref is case-preserving
    if kind in _LOWERCASE_CODE_ENTITIES:
        return (raw.lower(),)
    return (raw.upper(),)


def natural_key_token(spec: EntitySpec, values: dict[str, Any]) -> str:
    return "|".join(natural_key_parts(spec, values))


def natural_key_display(spec: EntitySpec, values: dict[str, Any]) -> str:
    joined = ":".join(part for part in natural_key_parts(spec, values) if part)
    return joined[:255] or "(unknown)"


def validate_row(
    spec: EntitySpec, headers: tuple[str, ...], cells: tuple[str, ...]
) -> tuple[dict[str, Any], list[RowIssue]]:
    """THE single validation path. Identical at preview AND execution."""
    raw = {header: cell.strip() for header, cell in zip(headers, cells, strict=True)}
    values: dict[str, Any] = {}
    issues: list[RowIssue] = []
    lowercase_codes = spec.entity_type in _LOWERCASE_CODE_ENTITIES

    for field in spec.fields:
        text_value = raw.get(field.name, "")
        if not text_value:
            if field.required:
                issues.append(
                    RowIssue(
                        field.name,
                        "required",
                        f"{field.name} is required.",
                        f"Provide a value for {field.name}.",
                        True,
                    )
                )
            continue
        if len(text_value) > field.max_length:
            issues.append(
                RowIssue(
                    field.name,
                    "too_long",
                    f"{field.name} exceeds {field.max_length} characters.",
                    "Shorten the value.",
                    True,
                )
            )
            continue

        if field.kind == KIND_TEXT:
            values[field.name] = text_value
        elif field.kind in (KIND_CODE, KIND_REF):
            if field.kind == KIND_REF:
                values[field.name] = text_value.upper()
            elif lowercase_codes:
                normalized = _domain_call(
                    field.name,
                    issues,
                    "Use lowercase letters, digits and underscores.",
                    partial(
                        product_rules.normalize_identifier,
                        text_value,
                        field=field.name,
                    ),
                )
                if normalized is not None:
                    values[field.name] = normalized
            else:
                normalized = _domain_call(
                    field.name,
                    issues,
                    "Use A-Z, 0-9 and '.', '_', '/', '-' without spaces.",
                    partial(
                        product_rules.normalize_code,
                        text_value,
                        field=field.name,
                        max_length=field.max_length,
                        error=ProductInvalidError,
                    ),
                )
                if normalized is not None:
                    if spec.entity_type == "unit" and normalized in RESERVED_CODES:
                        issues.append(
                            RowIssue(
                                field.name,
                                "reserved_code",
                                f"{normalized} is reserved for the standard catalogue.",
                                "Provision the standard catalogue instead.",
                                True,
                            )
                        )
                    else:
                        values[field.name] = normalized
        elif field.kind == KIND_ENUM:
            lowered = text_value.lower()
            if lowered not in field.choices:
                issues.append(
                    RowIssue(
                        field.name,
                        "invalid_choice",
                        f"{field.name} must be one of {list(field.choices)}.",
                        f"Use one of: {', '.join(field.choices)}.",
                        True,
                    )
                )
            else:
                values[field.name] = lowered
        elif field.kind == KIND_BOOL:
            lowered = text_value.lower()
            if lowered in _BOOL_TRUE:
                values[field.name] = True
            elif lowered in _BOOL_FALSE:
                values[field.name] = False
            else:
                issues.append(
                    RowIssue(
                        field.name,
                        "invalid_boolean",
                        f"{field.name} must be true/false, yes/no or 1/0.",
                        "Use true or false.",
                        True,
                    )
                )
        elif field.kind == KIND_DECIMAL:
            if field.name in _POSITIVE_DECIMAL_FIELDS:
                parsed = _domain_call(
                    field.name,
                    issues,
                    "Use a positive exact decimal such as 37.32417216.",
                    partial(uom_rules.validate_factor, text_value),
                )
            else:
                parsed = _domain_call(
                    field.name,
                    issues,
                    "Use a finite exact decimal within 12 decimal places.",
                    partial(uom_rules.validate_quantity, text_value),
                )
            if parsed is not None:
                values[field.name] = str(parsed)
        elif field.kind == KIND_CODE_LIST:
            parts = [p.strip() for p in text_value.split("|") if p.strip()]
            normalized_options = _domain_call(
                field.name,
                issues,
                "Use pipe-separated lowercase codes, e.g. raw|sella.",
                partial(
                    product_rules.normalize_options,
                    "enum",
                    [{"code": code} for code in parts],
                ),
            )
            if normalized_options is not None:
                values[field.name] = [item["code"] for item in normalized_options]

    # Cross-field domain rules, delegated to the SAME validators the handlers use.
    if "value_type" in values:
        value_type = values["value_type"]
        if value_type == "enum" and "options" not in values:
            issues.append(
                RowIssue(
                    "options",
                    "required",
                    "options is required when value_type is enum.",
                    "Provide pipe-separated option codes.",
                    True,
                )
            )
        if value_type != "enum" and "options" in values:
            issues.append(
                RowIssue(
                    "options",
                    "not_allowed",
                    "options is only valid when value_type is enum.",
                    "Remove the options column value.",
                    True,
                )
            )
        _domain_call(
            "min_value",
            issues,
            "min_value must not exceed max_value.",
            partial(
                product_rules.validate_range,
                value_type,
                values.get("min_value"),
                values.get("max_value"),
            ),
        )
    # P2RES parity §8: deterministic cross-field rules the handlers enforce.
    if (
        "from_unit_code" in values
        and "to_unit_code" in values
        and str(values["from_unit_code"]).upper() == str(values["to_unit_code"]).upper()
    ):
        issues.append(
            RowIssue(
                "to_unit_code",
                "identical_units",
                "Source and target units must differ.",
                "Choose a different target unit.",
                True,
            )
        )
    if (
        "code" in values
        and "parent_code" in values
        and str(values["code"]).upper() == str(values["parent_code"]).upper()
    ):
        issues.append(
            RowIssue(
                "parent_code",
                "self_parent",
                "A category cannot be its own parent.",
                "Use a different parent code or leave it empty.",
                True,
            )
        )
    if "party_type" in values:
        _domain_call(
            "registration_number",
            issues,
            "registration_number is only valid for organization parties.",
            partial(
                party_rules.validate_registration_for_type,
                values["party_type"],
                values.get("registration_number"),
            ),
        )
    return values, issues


def sanitize_export_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection WITHOUT changing stored data.

    F8: detection normalizes with NFKC (folding the full-width forms U+FF0B,
    U+FF0D, U+FF1D and U+FF20 to ASCII) and strips ALL leading whitespace, so
    tab, CR, LF and Unicode spaces are covered. The ORIGINAL text is preserved
    after the neutralizing quote.

    LIMITATION: quoting plus a leading quote is a mitigation, not a universal
    guarantee across every spreadsheet application. See the module charter.
    """
    text_value = "" if value is None else str(value)
    probe = unicodedata.normalize("NFKC", text_value).lstrip()
    if probe and probe[0] in _FORMULA_CHARS:
        return "'" + text_value
    return text_value


def render_csv(headers: tuple[str, ...], rows: list[tuple[Any, ...]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_export_cell(cell) for cell in row])
    return buffer.getvalue()


def truncate_detail(value: str) -> str:
    return value[:MAX_DETAIL_LENGTH]
