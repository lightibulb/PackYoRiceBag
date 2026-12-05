"""Read models for the org module."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class OrganizationView:
    id: uuid.UUID
    code: str
    name: str
    status: str


@dataclass(frozen=True)
class BranchView:
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    status: str


@dataclass(frozen=True)
class WarehouseView:
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    status: str
