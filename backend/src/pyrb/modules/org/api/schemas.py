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


class OrganizationProvisionRequest(BaseModel):
    """Platform-only provisioning payload (Batch E/K)."""

    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    admin_login_identity: str = Field(min_length=3, max_length=255)
    admin_password: str = Field(min_length=8, max_length=256)
    admin_display_name: str = Field(min_length=1, max_length=255)


class OrganizationProvisionResponse(BaseModel):
    """Returned by platform-only provisioning (Batch E)."""

    id: uuid.UUID
    code: str
    name: str
    status: str
