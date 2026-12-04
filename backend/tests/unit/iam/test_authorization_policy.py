# Pure policy tests. No database, no ORM import (P0.4 D4).
from __future__ import annotations

import re
import uuid

import pytest

from pyrb.modules.iam.application.permissions import CATALOGUE
from pyrb.modules.iam.domain.authorization import AuthorizationContext, assert_no_escalation
from pyrb.modules.iam.domain.errors import EscalationDeniedError

CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$")


def _context(codes: frozenset[str]) -> AuthorizationContext:
    return AuthorizationContext(user_id=uuid.uuid4(), org_id=uuid.uuid4(), permissions=codes)


def test_context_denies_permission_it_does_not_hold() -> None:
    context = _context(frozenset({"iam:users.read"}))
    assert context.has("iam:users.read") is True
    assert context.has("iam:users.deactivate") is False


def test_empty_context_grants_nothing() -> None:
    assert _context(frozenset()).has("iam:users.read") is False


def test_escalation_guard_allows_subset() -> None:
    context = _context(frozenset({"iam:users.read", "iam:roles.read"}))
    assert_no_escalation(context, frozenset({"iam:users.read"}))


def test_escalation_guard_allows_empty_request() -> None:
    assert_no_escalation(_context(frozenset()), frozenset())


def test_escalation_guard_rejects_authority_not_held() -> None:
    context = _context(frozenset({"iam:users.read"}))
    with pytest.raises(EscalationDeniedError):
        assert_no_escalation(context, frozenset({"iam:users.roles.grant"}))


def test_catalogue_codes_are_unique() -> None:
    codes = [code for code, _ in CATALOGUE]
    assert len(codes) == len(set(codes))


def test_catalogue_codes_follow_approved_convention() -> None:
    for code, description in CATALOGUE:
        assert CODE_PATTERN.match(code), code
        assert code.split(":", 1)[0] == "iam"
        assert description.strip() != ""
