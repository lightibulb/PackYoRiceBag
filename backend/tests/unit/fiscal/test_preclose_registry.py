# P1.5 D7: pre-close extension point. No database, no ORM import.
#
# The registry only iterates validators; it never dereferences the session or the
# period. The sentinels below are typed Any so this stays a pure unit test without
# importing SQLAlchemy models (P0.4 D4).
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from pyrb.modules.fiscal.application import preclose
from pyrb.modules.fiscal.domain.fiscal import FiscalPreCloseBlockedError

_NO_SESSION: Any = None
_NO_PERIOD: Any = None


class _NoOp:
    name = "noop"

    def validate(self, session: Any, *, period: Any) -> None:
        return None


class _Blocker:
    name = "blocker"

    def validate(self, session: Any, *, period: Any) -> None:
        raise FiscalPreCloseBlockedError()


class _Exploder:
    name = "exploder"

    def validate(self, session: Any, *, period: Any) -> None:
        raise RuntimeError("downstream module failure")


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    preclose.clear_validators()
    yield
    preclose.clear_validators()


def test_no_validators_reports_empty_not_success() -> None:
    assert preclose.run_pre_close(_NO_SESSION, period=_NO_PERIOD) == ()


def test_registered_validator_name_is_reported() -> None:
    preclose.register_validator(_NoOp())
    assert preclose.run_pre_close(_NO_SESSION, period=_NO_PERIOD) == ("noop",)


def test_duplicate_registration_is_rejected() -> None:
    preclose.register_validator(_NoOp())
    with pytest.raises(ValueError):
        preclose.register_validator(_NoOp())


def test_blocker_propagates_domain_error() -> None:
    preclose.register_validator(_Blocker())
    with pytest.raises(FiscalPreCloseBlockedError):
        preclose.run_pre_close(_NO_SESSION, period=_NO_PERIOD)


def test_unexpected_failure_is_translated_not_swallowed() -> None:
    preclose.register_validator(_Exploder())
    with pytest.raises(FiscalPreCloseBlockedError):
        preclose.run_pre_close(_NO_SESSION, period=_NO_PERIOD)
