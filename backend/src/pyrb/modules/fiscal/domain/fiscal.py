"""Pure fiscal calendar rules and error taxonomy (P1.5).

DATE CONVENTION (D2): every interval is HALF-OPEN [start_date, end_date).
start_date inclusive, end_date EXCLUSIVE, identically in DB, domain and API.
A period covering July 2026 is 2026-07-01 -> 2026-08-01.

No SQLAlchemy and no FastAPI: unit-testable without PostgreSQL.
"""

from __future__ import annotations

import calendar
import itertools
from datetime import date

from pyrb.platform.errors import AppError

PERIOD_TYPE_MONTHLY = "monthly"
PERIOD_TYPE_QUARTERLY = "quarterly"
PERIOD_TYPE_ANNUAL = "annual"
PERIOD_TYPE_CUSTOM = "custom"
PERIOD_TYPES = frozenset(
    {PERIOD_TYPE_MONTHLY, PERIOD_TYPE_QUARTERLY, PERIOD_TYPE_ANNUAL, PERIOD_TYPE_CUSTOM}
)

STATUS_OPEN = "open"
STATUS_CLOSED = "closed"
PERIOD_STATUSES = frozenset({STATUS_OPEN, STATUS_CLOSED})

YEAR_STATUS_ACTIVE = "active"
YEAR_STATUS_CLOSED = "closed"
YEAR_STATUSES = frozenset({YEAR_STATUS_ACTIVE, YEAR_STATUS_CLOSED})

MAX_GENERATED_PERIODS = 1200


class FiscalBoundaryError(AppError):
    status_code = 400
    code = "fiscal.invalid_date_boundary"
    title = "Invalid Date Boundary"
    safe_detail = "The supplied date boundaries are not valid."


class FiscalPeriodTypeError(AppError):
    status_code = 400
    code = "fiscal.invalid_period_type"
    title = "Invalid Period Type"
    safe_detail = "The period type is not supported."


class FiscalLabelError(AppError):
    status_code = 400
    code = "fiscal.invalid_label"
    title = "Invalid Label"
    safe_detail = "A non-empty label is required."


class FiscalReopenReasonRequiredError(AppError):
    status_code = 400
    code = "fiscal.reopen_reason_required"
    title = "Reopen Reason Required"
    safe_detail = "Reopening a closed period requires a written justification."


class FiscalYearNotFoundError(AppError):
    status_code = 404
    code = "fiscal.year_not_found"
    title = "Fiscal Year Not Found"
    safe_detail = "The fiscal year does not exist in this organization."


class FiscalPeriodNotFoundError(AppError):
    status_code = 404
    code = "fiscal.period_not_found"
    title = "Fiscal Period Not Found"
    safe_detail = "The fiscal period does not exist in this organization."


class FiscalOverlapError(AppError):
    status_code = 409
    code = "fiscal.period_overlap"
    title = "Overlapping Fiscal Periods"
    safe_detail = "The period overlaps an existing period in this fiscal year."


class FiscalYearOverlapError(AppError):
    status_code = 409
    code = "fiscal.year_overlap"
    title = "Overlapping Fiscal Years"
    safe_detail = "The fiscal year overlaps an existing year in this organization."


class FiscalCoverageError(AppError):
    status_code = 409
    code = "fiscal.period_coverage_incomplete"
    title = "Incomplete Period Coverage"
    safe_detail = "The periods do not cover the fiscal year without gaps."


class FiscalSequenceError(AppError):
    status_code = 409
    code = "fiscal.invalid_period_sequence"
    title = "Invalid Period Sequence"
    safe_detail = "Period sequence numbers must be contiguous from 1."


class FiscalPeriodsExistError(AppError):
    status_code = 409
    code = "fiscal.periods_already_exist"
    title = "Periods Already Exist"
    safe_detail = "This fiscal year already has periods; generation is not repeated."


class FiscalPeriodStateError(AppError):
    status_code = 409
    code = "fiscal.invalid_period_state"
    title = "Invalid Period State"
    safe_detail = "The period is not in a state permitting this operation."


class FiscalPeriodClosedError(AppError):
    status_code = 409
    code = "fiscal.period_closed"
    title = "Fiscal Period Closed"
    safe_detail = "The transaction date falls in a closed fiscal period."


class FiscalDateNotCoveredError(AppError):
    status_code = 409
    code = "fiscal.date_not_covered"
    title = "Date Not Covered"
    safe_detail = "No fiscal period in this organization covers the supplied date."


class FiscalAmbiguousPeriodError(AppError):
    status_code = 409
    code = "fiscal.ambiguous_period"
    title = "Ambiguous Fiscal Period"
    safe_detail = "More than one fiscal period covers the supplied date."


class FiscalPreCloseBlockedError(AppError):
    status_code = 409
    code = "fiscal.pre_close_blocked"
    title = "Period Close Blocked"
    safe_detail = "A pre-close validation rejected closing this period."


class FiscalYearClosedError(AppError):
    status_code = 409
    code = "fiscal.year_closed"
    title = "Fiscal Year Closed"
    safe_detail = "The fiscal year is closed and rejects new or reopened periods."


class FiscalOpenPeriodsExistError(AppError):
    status_code = 409
    code = "fiscal.open_periods_exist"
    title = "Open Periods Exist"
    safe_detail = "Close every period before closing the fiscal year."


class FiscalYearLabelConflictError(AppError):
    status_code = 409
    code = "fiscal.year_label_conflict"
    title = "Fiscal Year Label Conflict"
    safe_detail = "A fiscal year with that label already exists in this organization."


class FiscalPeriodConflictError(AppError):
    status_code = 409
    code = "fiscal.period_conflict"
    title = "Fiscal Period Conflict"
    safe_detail = "A period with that label or sequence already exists in this year."


def require_label(label: str) -> str:
    cleaned = label.strip()
    if not cleaned:
        raise FiscalLabelError()
    return cleaned


def validate_interval(start_date: date, end_date: date) -> None:
    if start_date >= end_date:
        raise FiscalBoundaryError()


def validate_within_year(
    *, period_start: date, period_end: date, year_start: date, year_end: date
) -> None:
    validate_interval(period_start, period_end)
    validate_interval(year_start, year_end)
    if period_start < year_start or period_end > year_end:
        raise FiscalBoundaryError()


def intervals_overlap(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    """Half-open overlap. Adjacent intervals (a_end == b_start) do NOT overlap."""
    return a_start < b_end and b_start < a_end


def assert_no_overlap(
    *, candidate_start: date, candidate_end: date, existing: list[tuple[date, date]]
) -> None:
    for other_start, other_end in existing:
        if intervals_overlap(candidate_start, candidate_end, other_start, other_end):
            raise FiscalOverlapError()


def assert_no_year_overlap(
    *, candidate_start: date, candidate_end: date, existing: list[tuple[date, date]]
) -> None:
    for other_start, other_end in existing:
        if intervals_overlap(candidate_start, candidate_end, other_start, other_end):
            raise FiscalYearOverlapError()


def assert_continuous_coverage(
    *, year_start: date, year_end: date, intervals: list[tuple[date, date]]
) -> None:
    if not intervals:
        raise FiscalCoverageError()
    ordered = sorted(intervals, key=lambda pair: pair[0])
    if ordered[0][0] != year_start or ordered[-1][1] != year_end:
        raise FiscalCoverageError()
    for previous, current in itertools.pairwise(ordered):
        if previous[1] != current[0]:
            raise FiscalCoverageError()


def assert_contiguous_sequences(sequences: list[int]) -> None:
    if sorted(sequences) != list(range(1, len(sequences) + 1)):
        raise FiscalSequenceError()


def add_months_anchored(anchor: date, months: int) -> date:
    """Advance whole months from the ORIGINAL anchor, clamping to month length.

    Anchoring avoids drift: 2026-01-31 -> 2026-02-28 -> 2026-03-31 -> 2026-04-30.
    """
    total = (anchor.year * 12 + (anchor.month - 1)) + months
    year, month = divmod(total, 12)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def generated_period_label(*, period_type: str, sequence: int, start_date: date) -> str:
    """Deterministic label, unique within a fiscal year."""
    if period_type == PERIOD_TYPE_MONTHLY:
        return f"{start_date.year}-{start_date.month:02d}"
    if period_type == PERIOD_TYPE_QUARTERLY:
        return f"Q{sequence}"
    return "FY"


def generate_boundaries(
    *, year_start: date, year_end: date, period_type: str
) -> list[tuple[date, date]]:
    """Deterministic, gap-free, half-open boundaries. Never assumes a January start."""
    validate_interval(year_start, year_end)
    if period_type not in PERIOD_TYPES:
        raise FiscalPeriodTypeError()
    if period_type in (PERIOD_TYPE_ANNUAL, PERIOD_TYPE_CUSTOM):
        return [(year_start, year_end)]

    step = 1 if period_type == PERIOD_TYPE_MONTHLY else 3
    edges: list[date] = [year_start]
    index = 1
    while True:
        if index > MAX_GENERATED_PERIODS:
            raise FiscalBoundaryError()
        edge = add_months_anchored(year_start, step * index)
        if edge >= year_end:
            break
        edges.append(edge)
        index += 1
    edges.append(year_end)
    return list(itertools.pairwise(edges))
