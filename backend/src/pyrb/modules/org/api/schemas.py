"""Org API schemas."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class BranchCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)


class WarehouseCreateRequest(BaseModel):
    branch_id: uuid.UUID
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)


class BranchResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    status: str


class WarehouseResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    status: str


class OrganizationProvisionResponse(BaseModel):
    """Returned by platform-only provisioning (Batch E)."""

    id: uuid.UUID
    code: str
    name: str
    status: str
