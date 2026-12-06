# P1.5 pure fiscal rule tests. Half-open intervals [start, end). No database.
from __future__ import annotations

from datetime import date

import pytest

from pyrb.modules.fiscal.domain.fiscal import (
    FiscalBoundaryError,
    FiscalCoverageError,
    FiscalOverlapError,
    FiscalSequenceError,
    add_months_anchored,
    assert_contiguous_sequences,
    assert_continuous_coverage,
    assert_no_overlap,
    generate_boundaries,
    intervals_overlap,
    validate_interval,
    validate_within_year,
)


def test_interval_requires_start_before_end() -> None:
    validate_interval(date(2026, 7, 1), date(2026, 8, 1))
    with pytest.raises(FiscalBoundaryError):
        validate_interval(date(2026, 7, 1), date(2026, 7, 1))
    with pytest.raises(FiscalBoundaryError):
        validate_interval(date(2026, 8, 1), date(2026, 7, 1))


def test_adjacent_half_open_intervals_do_not_overlap() -> None:
    assert not intervals_overlap(
        date(2026, 7, 1), date(2026, 8, 1), date(2026, 8, 1), date(2026, 9, 1)
    )


def test_true_overlap_is_detected() -> None:
    assert intervals_overlap(
        date(2026, 7, 1), date(2026, 8, 15), date(2026, 8, 1), date(2026, 9, 1)
    )


def test_assert_no_overlap_rejects_conflict() -> None:
    existing = [(date(2026, 7, 1), date(2026, 8, 1))]
    assert_no_overlap(
        candidate_start=date(2026, 8, 1), candidate_end=date(2026, 9, 1), existing=existing
    )
    with pytest.raises(FiscalOverlapError):
        assert_no_overlap(
            candidate_start=date(2026, 7, 15),
            candidate_end=date(2026, 8, 15),
            existing=existing,
        )


def test_period_must_lie_within_year() -> None:
    validate_within_year(
        period_start=date(2026, 7, 1),
        period_end=date(2026, 8, 1),
        year_start=date(2026, 7, 1),
        year_end=date(2027, 7, 1),
    )
    with pytest.raises(FiscalBoundaryError):
        validate_within_year(
            period_start=date(2026, 6, 1),
            period_end=date(2026, 7, 1),
            year_start=date(2026, 7, 1),
            year_end=date(2027, 7, 1),
        )
    with pytest.raises(FiscalBoundaryError):
        validate_within_year(
            period_start=date(2027, 6, 1),
            period_end=date(2027, 8, 1),
            year_start=date(2026, 7, 1),
            year_end=date(2027, 7, 1),
        )


def test_monthly_generation_from_july_start_is_gap_free() -> None:
    start, end = date(2026, 7, 1), date(2027, 7, 1)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="monthly")
    assert len(periods) == 12
    assert periods[0] == (date(2026, 7, 1), date(2026, 8, 1))
    assert periods[-1] == (date(2027, 6, 1), date(2027, 7, 1))
    assert_continuous_coverage(year_start=start, year_end=end, intervals=periods)


def test_monthly_generation_handles_leap_year_february() -> None:
    start, end = date(2027, 12, 1), date(2028, 12, 1)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="monthly")
    february = next(p for p in periods if p[0].month == 2)
    assert february == (date(2028, 2, 1), date(2028, 3, 1))
    assert (february[1] - february[0]).days == 29


def test_monthly_generation_handles_non_leap_february() -> None:
    start, end = date(2026, 12, 1), date(2027, 12, 1)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="monthly")
    february = next(p for p in periods if p[0].month == 2)
    assert (february[1] - february[0]).days == 28


def test_month_end_anchor_does_not_drift() -> None:
    assert add_months_anchored(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months_anchored(date(2026, 1, 31), 2) == date(2026, 3, 31)
    assert add_months_anchored(date(2026, 1, 31), 3) == date(2026, 4, 30)


def test_generation_from_month_end_anchor_stays_contiguous() -> None:
    start, end = date(2026, 1, 31), date(2027, 1, 31)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="monthly")
    assert periods[0][0] == start
    assert periods[-1][1] == end
    assert_continuous_coverage(year_start=start, year_end=end, intervals=periods)


def test_short_year_produces_one_partial_period() -> None:
    start, end = date(2026, 7, 1), date(2026, 7, 20)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="monthly")
    assert periods == [(start, end)]


def test_quarterly_generation_from_arbitrary_start() -> None:
    start, end = date(2026, 4, 1), date(2027, 4, 1)
    periods = generate_boundaries(year_start=start, year_end=end, period_type="quarterly")
    assert len(periods) == 4
    assert_continuous_coverage(year_start=start, year_end=end, intervals=periods)


def test_annual_generation_is_single_period() -> None:
    start, end = date(2026, 7, 1), date(2027, 7, 1)
    assert generate_boundaries(year_start=start, year_end=end, period_type="annual") == [
        (start, end)
    ]


def test_coverage_rejects_gap() -> None:
    with pytest.raises(FiscalCoverageError):
        assert_continuous_coverage(
            year_start=date(2026, 7, 1),
            year_end=date(2026, 10, 1),
            intervals=[
                (date(2026, 7, 1), date(2026, 8, 1)),
                (date(2026, 9, 1), date(2026, 10, 1)),
            ],
        )


def test_coverage_rejects_wrong_outer_boundaries() -> None:
    with pytest.raises(FiscalCoverageError):
        assert_continuous_coverage(
            year_start=date(2026, 7, 1),
            year_end=date(2026, 10, 1),
            intervals=[(date(2026, 7, 1), date(2026, 9, 1))],
        )


def test_sequences_must_be_contiguous_from_one() -> None:
    assert_contiguous_sequences([1, 2, 3])
    assert_contiguous_sequences([3, 1, 2])
    with pytest.raises(FiscalSequenceError):
        assert_contiguous_sequences([1, 3])
    with pytest.raises(FiscalSequenceError):
        assert_contiguous_sequences([0, 1, 2])
