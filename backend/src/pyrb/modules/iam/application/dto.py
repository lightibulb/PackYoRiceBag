"""Public read models. The API layer never touches ORM classes directly (P0.2 D4/D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class RoleView:
    role_id: uuid.UUID
    org_id: uuid.UUID | None
    name: str
    description: str
    is_system: bool
    is_active: bool


@dataclass(frozen=True)
class PermissionView:
    code: str
    module: str
    description: str


@dataclass(frozen=True)
class UserView:
    user_id: uuid.UUID
    login_identity: str
    display_name: str
    is_active: bool
