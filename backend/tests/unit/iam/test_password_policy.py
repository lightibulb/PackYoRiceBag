# Unit tests for centralized IAM credential policy.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application.password_policy import (
    validate_login_identity,
    validate_password,
)
from pyrb.platform.errors import ValidationFailure


def test_valid_credentials_pass_policy() -> None:
    validate_login_identity("owner@example.com")
    validate_password("install-password")
    validate_password("a1b2c3d4")
    validate_password("ab" * 128)


def test_identity_bounds_and_blank_are_rejected() -> None:
    for identity in ("ab", "x" * 256, "   "):
        with pytest.raises(ValidationFailure) as exc_info:
            validate_login_identity(identity)
        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "validation.invalid_field"


def test_password_policy_rejects_short_long_blank_repeated_and_common() -> None:
    for password in (
        "short7!",
        "p" * 257,
        "        ",
        "aaaaaaaa",
        "password",
        "Password123",
    ):
        with pytest.raises(ValidationFailure) as exc_info:
            validate_password(password)
        assert exc_info.value.status_code == 422
        assert exc_info.value.errors[0]["loc"] == ["password"]
    with pytest.raises(ValidationFailure) as exc_info:
        validate_password("hunter2")
    assert "hunter2" not in exc_info.value.detail
