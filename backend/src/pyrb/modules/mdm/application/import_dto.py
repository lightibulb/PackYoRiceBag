"""P2.5 read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ImportJobView:
    id: uuid.UUID
    entity_type: str
    mode: str
    status: str
    file_name: str
    file_sha256: str
    byte_size: int
    row_count: int
    created_count: int
    failed_count: int
    blocked_count: int
    exists_count: int
    warning_count: int
    created_at: datetime
    updated_at: datetime
    previewed_at: datetime | None
    approved_at: datetime | None
    executed_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class ImportRowView:
    id: uuid.UUID
    row_number: int
    natural_key: str
    status: str
    entity_id: uuid.UUID | None
    error_code: str | None
    error_field: str | None
    error_detail: str | None
    warning_detail: str | None


@dataclass(frozen=True)
class FieldTemplateView:
    name: str
    kind: str
    required: bool
    max_length: int
    choices: tuple[str, ...]
    ref_entity: str
    help_text: str


@dataclass(frozen=True)
class ImportTemplateView:
    entity_type: str
    order: int
    natural_key_field: str
    help_text: str
    csv_header: str
    fields: tuple[FieldTemplateView, ...]


@dataclass(frozen=True)
class GovernanceFindingView:
    entity_type: str
    entity_id: uuid.UUID
    entity_code: str
    check: str
    severity: str
    message: str


@dataclass(frozen=True)
class ExportView:
    entity_type: str
    file_name: str
    row_count: int
    csv_text: str
