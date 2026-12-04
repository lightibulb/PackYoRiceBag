# Unit tests for the in-memory token bucket rate limiter. No database.
from __future__ import annotations

import pytest

from pyrb.modules.iam.application.rate_limit import RateLimitExceededError, TokenBucket


def test_consume_allows_up_to_burst_then_denies() -> None:
    bucket = TokenBucket(rate=0.0, burst=3)
    assert bucket.consume("a") is True
    assert bucket.consume("a") is True
    assert bucket.consume("a") is True
    assert bucket.consume("a") is False


def test_consume_refills_over_time(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 0.0}

    def fake_monotonic() -> float:
        return clock["now"]

    monkeypatch.setattr("pyrb.modules.iam.application.rate_limit.time.monotonic", fake_monotonic)
    bucket = TokenBucket(rate=1.0, burst=1)
    assert bucket.consume("a") is True
    assert bucket.consume("a") is False
    clock["now"] = 10.0
    assert bucket.consume("a") is True


def test_keys_are_independent() -> None:
    bucket = TokenBucket(rate=0.0, burst=1)
    assert bucket.consume("a") is True
    assert bucket.consume("a") is False
    assert bucket.consume("b") is True


def test_invalid_construction_is_rejected() -> None:
    with pytest.raises(ValueError):
        TokenBucket(rate=-1.0, burst=1)
    with pytest.raises(ValueError):
        TokenBucket(rate=1.0, burst=0)


def test_rate_limit_error_shape() -> None:
    err = RateLimitExceededError()
    assert err.status_code == 429
    assert err.code == "iam.rate_limited"
