# Edge-schema credential bounds. No database required; CI has argon2 installed.
from __future__ import annotations

import pytest
from pydantic import ValidationError

from pyrb.modules.iam.api.schemas import LoginRequest, UserCreateRequest
from pyrb.modules.org.api.schemas import OrganizationProvisionRequest


def test_login_request_bounds_identity_and_password_lengths() -> None:
    valid = LoginRequest(login_identity="owner@example.com", password="legacy-pw")
    assert valid.login_identity == "owner@example.com"

    for payload in (
        {"login_identity": "", "password": "x"},
        {"login_identity": "ab", "password": "x"},
        {"login_identity": "x" * 256, "password": "x"},
        {"login_identity": "owner@example.com", "password": ""},
        {"login_identity": "owner@example.com", "password": "p" * 257},
    ):
        with pytest.raises(ValidationError):
            LoginRequest(**payload)


def test_creation_and_provisioning_schemas_share_policy_bounds() -> None:
    created = UserCreateRequest(
        login_identity="owner@example.com",
        password="install-password",
        display_name="Owner",
    )
    assert created.login_identity == "owner@example.com"
    provisioned = OrganizationProvisionRequest(
        code="MILL01",
        name="My Mill",
        admin_login_identity="owner@example.com",
        admin_password="install-password",
        admin_display_name="Owner",
    )
    assert provisioned.admin_login_identity == "owner@example.com"

    with pytest.raises(ValidationError):
        UserCreateRequest(
            login_identity="ab",
            password="install-password",
            display_name="Owner",
        )
    with pytest.raises(ValidationError):
        OrganizationProvisionRequest(
            code="MILL01",
            name="My Mill",
            admin_login_identity="owner@example.com",
            admin_password="short",
            admin_display_name="Owner",
        )
