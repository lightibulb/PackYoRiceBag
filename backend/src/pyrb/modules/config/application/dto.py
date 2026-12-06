"""Configuration read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class SettingValueView:
    key: str
    scope: str
    organization_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    value: Any
    version: int
    updated_at: datetime
    updated_by_id: uuid.UUID | None


@dataclass(frozen=True)
class ResolvedValue:
    """Effective value with provenance. source describes where it came from."""

    key: str
    value: Any
    source: str  # 'branch' | 'organization' | 'system' | 'default'
    version: int | None
    sensitive: bool
