"""Config API schemas. `value` is Any because JSON carries the key's own type."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Scope = Literal["system", "organization", "branch"]


class SetValueRequest(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    scope: Scope
    value: Any
    branch_id: uuid.UUID | None = None
    expected_version: int | None = None
    reason: str | None = Field(default=None, max_length=2000)


class ResetValueRequest(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    scope: Scope
    branch_id: uuid.UUID | None = None
    expected_version: int
    reason: str | None = Field(default=None, max_length=2000)


class SystemSetValueRequest(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    value: Any
    expected_version: int | None = None
    reason: str | None = Field(default=None, max_length=2000)


class SettingValueResponse(BaseModel):
    key: str
    scope: str
    organization_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    value: Any
    version: int
    updated_at: datetime
    updated_by_id: uuid.UUID | None


class ResolvedResponse(BaseModel):
    key: str
    value: Any
    source: str
    version: int | None
    sensitive: bool
