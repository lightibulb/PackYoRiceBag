"""Centralized IAM credential policy for creation, provisioning, and bootstrap.

Shape bounds are repeated at HTTP edges for early rejection; the application
policy is authoritative for every write path. Login only bounds field length so
legacy credentials remain verifiable and wrong passwords still reach the
rate-limit/lockout path instead of becoming a validation oracle.

Policy is deliberately length-based plus a small common-password denylist and a
repeated-character guard. It does not impose composition rules that encourage
predictable substitutions; passwords are never logged or echoed in errors.
"""

from __future__ import annotations

from typing import Any

from pyrb.platform.errors import ValidationFailure

LOGIN_IDENTITY_MIN_LENGTH = 3
LOGIN_IDENTITY_MAX_LENGTH = 255
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 256

_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "12345678",
        "123456789",
        "1234567890",
        "abc12345",
        "admin123",
        "changeme",
        "iloveyou",
        "letmein",
        "passw0rd",
        "password",
        "password123",
        "p@ssw0rd",
        "qwerty123",
        "welcome",
    }
)


def _invalid(field: str, message: str) -> ValidationFailure:
    error: dict[str, Any] = {"loc": [field], "msg": message, "type": "value_error"}
    return ValidationFailure(message, errors=[error])


def validate_login_identity(login_identity: str) -> None:
    if not (LOGIN_IDENTITY_MIN_LENGTH <= len(login_identity) <= LOGIN_IDENTITY_MAX_LENGTH):
        raise _invalid(
            "login_identity",
            f"login_identity must be {LOGIN_IDENTITY_MIN_LENGTH}-"
            f"{LOGIN_IDENTITY_MAX_LENGTH} characters.",
        )
    if not login_identity.strip():
        raise _invalid("login_identity", "login_identity must not be blank.")


def validate_password(password: str) -> None:
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        raise _invalid(
            "password",
            f"password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters.",
        )
    if not password.strip():
        raise _invalid("password", "password must not be blank.")
    if len(set(password)) == 1:
        raise _invalid("password", "password must not repeat a single character.")
    if password.casefold() in _COMMON_PASSWORDS:
        raise _invalid("password", "password is too common.")
