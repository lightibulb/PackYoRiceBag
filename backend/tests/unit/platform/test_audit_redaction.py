# Unit tests for audit metadata redaction. No database.
from __future__ import annotations

from pyrb.platform.audit.redaction import REDACTED, bound_metadata, redact_metadata


def test_password_is_redacted() -> None:
    out = redact_metadata({"username": "alice", "password": "hunter2"})
    assert out["username"] == "alice"
    assert out["password"] == REDACTED


def test_password_hash_is_redacted() -> None:
    out = redact_metadata({"password_hash": "$argon2id$v=19$..."})
    assert out["password_hash"] == REDACTED


def test_token_and_api_key_are_redacted() -> None:
    out = redact_metadata({"access_token": "abc", "api_key": "xyz", "csrf_token": "t"})
    assert out["access_token"] == REDACTED
    assert out["api_key"] == REDACTED
    assert out["csrf_token"] == REDACTED


def test_authorization_header_is_redacted() -> None:
    out = redact_metadata({"authorization": "Bearer secret", "method": "POST"})
    assert out["authorization"] == REDACTED
    assert out["method"] == "POST"


def test_nested_secrets_are_redacted_recursively() -> None:
    payload = {"changes": {"before": {"password": "old"}, "after": {"password": "new"}}}
    out = redact_metadata(payload)
    assert out["changes"]["before"]["password"] == REDACTED
    assert out["changes"]["after"]["password"] == REDACTED


def test_secrets_inside_lists_are_redacted() -> None:
    payload = {"items": [{"secret": "s"}, {"name": "n"}]}
    out = redact_metadata(payload)
    assert out["items"][0]["secret"] == REDACTED
    assert out["items"][1]["name"] == "n"


def test_non_sensitive_data_is_preserved() -> None:
    payload = {"role": "manager", "count": 3, "active": True, "tags": ["a", "b"]}
    out = redact_metadata(payload)
    assert out == payload


def test_excessive_depth_is_truncated() -> None:
    payload: dict = {"level0": "x"}
    current = payload
    for i in range(1, 12):
        child: dict = {}
        current[f"level{i}"] = child
        current = child
    out = bound_metadata(payload)
    assert "[TRUNCATED_DEPTH]" in str(out)


def test_excessive_size_is_replaced_with_marker() -> None:
    payload = {"blob": "x" * 20000}
    out = bound_metadata(payload)
    assert out == {"_truncated": True, "_reason": "metadata_exceeded_size_limit"}


def test_bare_key_field_is_still_redacted() -> None:
    """A field genuinely named 'key' may hold key material; redaction is not weakened."""
    out = redact_metadata({"key": "secret-material"})
    assert out["key"] == REDACTED


def test_setting_key_identifier_is_preserved() -> None:
    """Audit evidence must survive: the config setting identifier is not a secret."""
    out = redact_metadata({"setting_key": "org.locale", "scope": "organization"})
    assert out["setting_key"] == "org.locale"
    assert out["scope"] == "organization"


def test_phone_fields_are_redacted() -> None:
    """P2.1 defense in depth: mdm never emits phone values, but any future
    caller that does must be redacted. Evidence ids survive."""
    out = redact_metadata(
        {
            "phone": "+923001234567",
            "phone_normalized": "923001234567",
            "party_id": "abc",
            "changed_fields": ["phone"],
        }
    )
    assert out["phone"] == REDACTED
    assert out["phone_normalized"] == REDACTED
    assert out["party_id"] == "abc"
    assert out["changed_fields"] == ["phone"]
