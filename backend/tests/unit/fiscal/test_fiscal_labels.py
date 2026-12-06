# P1.5 label and reason validation. No database.
from __future__ import annotations

from datetime import date

import pytest

from pyrb.modules.fiscal.domain.fiscal import (
    FiscalLabelError,
    FiscalYearOverlapError,
    assert_no_year_overlap,
    generated_period_label,
    require_label,
)


def test_require_label_trims_and_rejects_blank() -> None:
    assert require_label("  FY2026  ") == "FY2026"
    with pytest.raises(FiscalLabelError):
        require_label("   ")
    with pytest.raises(FiscalLabelError):
        require_label("")


def test_generated_monthly_labels_are_unique_across_a_year() -> None:
    labels = [
        generated_period_label(period_type="monthly", sequence=i, start_date=date(2026, m, 1))
        for i, m in enumerate(range(1, 13), start=1)
    ]
    assert len(set(labels)) == 12
    assert labels[0] == "2026-01"


def test_generated_quarterly_labels_use_sequence() -> None:
    assert (
        generated_period_label(period_type="quarterly", sequence=2, start_date=date(2026, 10, 1))
        == "Q2"
    )


def test_annual_and_custom_share_the_fy_label() -> None:
    for kind in ("annual", "custom"):
        assert (
            generated_period_label(period_type=kind, sequence=1, start_date=date(2026, 7, 1))
            == "FY"
        )


def test_year_overlap_uses_distinct_error_code() -> None:
    with pytest.raises(FiscalYearOverlapError):
        assert_no_year_overlap(
            candidate_start=date(2026, 7, 1),
            candidate_end=date(2027, 7, 1),
            existing=[(date(2026, 1, 1), date(2027, 1, 1))],
        )


def test_adjacent_years_do_not_overlap() -> None:
    assert_no_year_overlap(
        candidate_start=date(2027, 7, 1),
        candidate_end=date(2028, 7, 1),
        existing=[(date(2026, 7, 1), date(2027, 7, 1))],
    )
