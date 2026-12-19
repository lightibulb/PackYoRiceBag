"""IAM edge schemas. Shape validation only; invariants live in the application layer."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from pyrb.modules.iam.application.password_policy import (
    LOGIN_IDENTITY_MAX_LENGTH,
    LOGIN_IDENTITY_MIN_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)


class LoginRequest(BaseModel):
    login_identity: str = Field(
        min_length=LOGIN_IDENTITY_MIN_LENGTH,
        max_length=LOGIN_IDENTITY_MAX_LENGTH,
    )
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class LoginResponse(BaseModel):
    csrf_token: str
    user_id: uuid.UUID
    display_name: str


class SessionResponse(BaseModel):
    user_id: uuid.UUID
    display_name: str
    is_active: bool


class UserCreateRequest(BaseModel):
    login_identity: str = Field(
        min_length=LOGIN_IDENTITY_MIN_LENGTH,
        max_length=LOGIN_IDENTITY_MAX_LENGTH,
    )
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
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
