"""P2.5 edge schemas. Job status is NEVER client-supplied: state changes happen
only through dedicated action endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ImportEntityType = Literal[
    "party",
    "product_category",
    "product",
    "product_attribute",
    "unit",
    "product_unit",
    "product_conversion",
]
ImportStatusFilter = Literal[
    "uploaded",
    "preview_ready",
    "validation_failed",
    "approved",
    "processing",
    "completed",
    "completed_with_errors",
    "failed",
    "expired",
]
RowStatusFilter = Literal["pending", "blocked", "created", "failed", "already_exists"]


class ImportJobResponse(BaseModel):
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


class ImportRowResponse(BaseModel):
    id: uuid.UUID
    row_number: int
    natural_key: str
    status: str
    entity_id: uuid.UUID | None
    error_code: str | None
    error_field: str | None
    error_detail: str | None
    warning_detail: str | None


class FieldTemplateResponse(BaseModel):
    name: str
    kind: str
    required: bool
    max_length: int
    choices: list[str]
    ref_entity: str
    help_text: str


class ImportTemplateResponse(BaseModel):
    entity_type: str
    order: int
    natural_key_field: str
    help_text: str
    csv_header: str
    fields: list[FieldTemplateResponse]


class GovernanceFindingResponse(BaseModel):
    entity_type: str
    entity_id: uuid.UUID
    entity_code: str
    check: str
    severity: str
    message: str


class MasterDataExportResponse(BaseModel):
    """P25-21: typed response carrying the CSV payload.

    A bare StreamingResponse/Response would leave the 2xx contract untyped.
    The CSV text is delivered as a string field so the endpoint keeps a declared
    response model; formula neutralization is applied to csv_text only.
    """

    entity_type: str
    file_name: str
    row_count: int
    csv_text: str


class ImportPayloadPurgeResponse(BaseModel):
    """D1 purge + D10 expiration counters. Windows are echoed for audit."""

    older_than_days: int
    abandonment_window_days: int
    purged_count: int
    jobs_examined: int
    jobs_skipped: int
    jobs_affected: int
    abandoned_jobs_examined: int
    abandoned_jobs_skipped: int
    abandoned_jobs_expired: int
    abandoned_rows_cleared: int
