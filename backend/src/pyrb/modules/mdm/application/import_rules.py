"""Pure CSV, validation and export-safety rules (P2.5). No ORM, no HTTP.

Limits are hard and enforced BEFORE parsing work is done. Uploaded files are
never written to disk, so there is no path, temp-file or retention surface.

Export neutralization never changes stored values: it only prefixes a quote in
the generated CSV so a spreadsheet cannot execute a cell as a formula.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final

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

MAX_FILE_BYTES: Final = 1_048_576  # 1 MiB
MAX_ROWS: Final = 1000
MAX_COLUMNS: Final = 32
MAX_CELL_LENGTH: Final = 2000
MAX_DETAIL_LENGTH: Final = 500

_BOOL_TRUE: Final = frozenset({"true", "1", "yes", "y"})
_BOOL_FALSE: Final = frozenset({"false", "0", "no", "n"})
_FORMULA_PREFIXES: Final = ("=", "+", "-", "@", "\t", "\r")
_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,254}$")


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
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileInvalidError("The file must be UTF-8 encoded.") from exc
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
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


def _to_decimal(raw: str) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("not a decimal") from exc
    if not value.is_finite():
        raise ValueError("not finite")
    return value


def validate_row(
    spec: EntitySpec, headers: tuple[str, ...], cells: tuple[str, ...]
) -> tuple[dict[str, Any], list[RowIssue]]:
    """Field-level validation. Identical at preview AND execution."""
    raw = {header: cell.strip() for header, cell in zip(headers, cells, strict=True)}
    values: dict[str, Any] = {}
    issues: list[RowIssue] = []
    for field in spec.fields:
        text = raw.get(field.name, "")
        if not text:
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
        if len(text) > field.max_length:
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
        if field.kind in (KIND_TEXT, KIND_CODE, KIND_REF):
            values[field.name] = text
        elif field.kind == KIND_ENUM:
            lowered = text.lower()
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
            lowered = text.lower()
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
            try:
                _to_decimal(text)
            except ValueError:
                issues.append(
                    RowIssue(
                        field.name,
                        "invalid_decimal",
                        f"{field.name} must be a finite decimal string.",
                        "Use an exact decimal such as 37.32417216.",
                        True,
                    )
                )
            else:
                values[field.name] = text
        elif field.kind == KIND_CODE_LIST:
            parts = [part.strip().lower() for part in text.split("|") if part.strip()]
            if not parts or any(not _SNAKE.match(part) for part in parts):
                issues.append(
                    RowIssue(
                        field.name,
                        "invalid_code_list",
                        f"{field.name} must be pipe-separated lowercase codes.",
                        "Use values such as raw|steam|sella.",
                        True,
                    )
                )
            elif len(parts) != len(set(parts)):
                issues.append(
                    RowIssue(
                        field.name,
                        "duplicate_code",
                        f"{field.name} contains duplicate codes.",
                        "Remove the duplicate option code.",
                        True,
                    )
                )
            else:
                values[field.name] = parts
    if "value_type" in values:
        if values["value_type"] == "enum" and "options" not in values:
            issues.append(
                RowIssue(
                    "options",
                    "required",
                    "options is required when value_type is enum.",
                    "Provide pipe-separated option codes.",
                    True,
                )
            )
        if values["value_type"] != "enum" and "options" in values:
            issues.append(
                RowIssue(
                    "options",
                    "not_allowed",
                    "options is only valid when value_type is enum.",
                    "Remove the options column value.",
                    True,
                )
            )
    natural = values.get(spec.natural_key_field, "")
    if not isinstance(natural, str):
        natural = ""
    return values, issues


def natural_key_display(spec: EntitySpec, values: dict[str, Any]) -> str:
    parts = [str(values.get(spec.natural_key_field, ""))]
    if spec.entity_type in ("product_unit", "product_conversion"):
        parts.append(str(values.get("unit_code", values.get("from_unit_code", ""))))
    if spec.entity_type == "product_conversion":
        parts.append(str(values.get("to_unit_code", "")))
    return ":".join(part for part in parts if part)[:255] or "(unknown)"


def sanitize_export_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection WITHOUT changing stored data.

    A leading quote makes the cell text. Values that merely contain a dangerous
    character later are left alone. Leading whitespace is ignored when detecting
    the prefix, because spreadsheets trim it before evaluating.
    """
    text = "" if value is None else str(value)
    probe = text.lstrip(" ")
    if probe.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def render_csv(headers: tuple[str, ...], rows: list[tuple[Any, ...]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_export_cell(cell) for cell in row])
    return buffer.getvalue()


def truncate_detail(value: str) -> str:
    return value[:MAX_DETAIL_LENGTH]
