"""IAM edge schemas. Shape validation only; invariants live in the application layer."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    login_identity: str
    password: str


class LoginResponse(BaseModel):
    session_id: uuid.UUID
    csrf_token: str
    user_id: uuid.UUID
    display_name: str


class SessionResponse(BaseModel):
    user_id: uuid.UUID
    display_name: str
    is_active: bool


class UserCreateRequest(BaseModel):
    login_identity: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(min_length=1, max_length=255)


class UserResponse(BaseModel):
    user_id: uuid.UUID
    login_identity: str
    display_name: str
    is_active: bool


class MembershipRequest(BaseModel):
    user_id: uuid.UUID


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    permission_codes: list[str] = Field(default_factory=list)


class RoleUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class RolePermissionsRequest(BaseModel):
    permission_codes: list[str] = Field(default_factory=list)


class RoleResponse(BaseModel):
    role_id: uuid.UUID
    org_id: uuid.UUID | None
    name: str
    description: str
    is_system: bool
    is_active: bool


class PermissionResponse(BaseModel):
    code: str
    module: str
    description: str


class RoleGrantRequest(BaseModel):
    role_id: uuid.UUID


class EffectivePermissionsResponse(BaseModel):
    user_id: uuid.UUID
    org_id: uuid.UUID
    permissions: list[str]
