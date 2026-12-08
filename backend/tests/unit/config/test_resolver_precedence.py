# P1.5 resolver precedence tests. In-memory fakes; no PostgreSQL. The resolver's
# only external dependency is ConfigValueRepository.get; we substitute a stub that
# reads from a dict, keeping these tests hermetic and fast.
from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest

from pyrb.modules.config.application.registry import (
    ConfigKeyUnknownError,
    ConfigKeyUnsetError,
)
from pyrb.modules.config.application.resolver import resolve


@pytest.fixture(autouse=True)
def _no_branch_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests prove PRECEDENCE with a stubbed repository and no database.

    Batch F added a branch-ownership collaborator that needs a real session.
    It is stubbed here; real branch validation is proven by the integration
    suite. No precedence assertion is weakened.
    """
    monkeypatch.setattr(
        "pyrb.modules.config.application.resolver.assert_branch_usable",
        lambda *a, **k: None,
    )


class _FakeRow:
    def __init__(self, key: str, scope: str, value, version: int) -> None:
        self.key = key
        self.scope = scope
        self.value = value
        self.version = version
        self.organization_id = None
        self.branch_id = None


def _make_store(rows: dict[tuple[str, str], _FakeRow]):
    def fake_get(self, key, scope, org_id, branch_id):
        return rows.get((key, scope))

    return fake_get


def test_unknown_key_raises() -> None:
    with (
        patch(
            "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
            return_value=None,
        ),
        pytest.raises(ConfigKeyUnknownError),
    ):
        resolve(None, key="does.not.exist", org_id=uuid.uuid4())


def test_code_default_when_no_override() -> None:
    with patch(
        "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
        return_value=None,
    ):
        out = resolve(None, key="org.default_timezone", org_id=uuid.uuid4())
    assert out.value == "UTC"
    assert out.source == "default"
    assert out.version is None


def test_org_override_wins_over_code_default() -> None:
    store = {
        ("org.default_timezone", "organization"): _FakeRow(
            "org.default_timezone", "organization", "Asia/Karachi", version=3
        )
    }
    with patch(
        "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
        _make_store(store),
    ):
        out = resolve(None, key="org.default_timezone", org_id=uuid.uuid4())
    assert out.value == "Asia/Karachi"
    assert out.source == "organization"
    assert out.version == 3


def test_branch_override_wins_over_org_and_system() -> None:
    store = {
        ("org.default_timezone", "system"): _FakeRow(
            "org.default_timezone", "system", "Etc/UTC", version=1
        ),
        ("org.default_timezone", "organization"): _FakeRow(
            "org.default_timezone", "organization", "Asia/Karachi", version=2
        ),
        ("org.default_timezone", "branch"): _FakeRow(
            "org.default_timezone", "branch", "Asia/Dubai", version=4
        ),
    }
    with patch(
        "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
        _make_store(store),
    ):
        out = resolve(
            None,
            key="org.default_timezone",
            org_id=uuid.uuid4(),
            branch_id=uuid.uuid4(),
        )
    assert out.value == "Asia/Dubai"
    assert out.source == "branch"
    assert out.version == 4


def test_branch_value_is_skipped_when_key_disallows_branch_scope() -> None:
    """Locale is org-only. Even if a rogue row existed at branch scope, the
    resolver must not read it."""
    store = {
        ("org.locale", "branch"): _FakeRow("org.locale", "branch", "fr-FR", version=1),
        ("org.locale", "organization"): _FakeRow("org.locale", "organization", "ur-PK", version=2),
    }
    with patch(
        "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
        _make_store(store),
    ):
        out = resolve(
            None,
            key="org.locale",
            org_id=uuid.uuid4(),
            branch_id=uuid.uuid4(),
        )
    assert out.value == "ur-PK"
    assert out.source == "organization"


def test_unset_key_without_default_raises() -> None:
    """org.default_currency has no default. With no stored value, resolution raises."""
    with (
        patch(
            "pyrb.modules.config.application.resolver.ConfigValueRepository.get",
            return_value=None,
        ),
        pytest.raises(ConfigKeyUnsetError),
    ):
        resolve(None, key="org.default_currency", org_id=uuid.uuid4())
