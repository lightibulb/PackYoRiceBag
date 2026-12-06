# Guards against the R7-class defect: Base metadata prefixes CheckConstraint names,
# so ORM suffixes must resolve to the exact names migration 0011 creates.
from __future__ import annotations

from pyrb.modules.fiscal.infrastructure import models


def _constraints(table) -> set[str]:
    return {c.name for c in table.constraints if c.name}


def _indexes(table) -> set[str]:
    return {i.name for i in table.indexes if i.name}


def test_fiscal_year_constraint_names_match_migration() -> None:
    names = _constraints(models.FiscalYear.__table__)
    assert "ck_fiscal_year_start_before_end" in names
    assert "ck_fiscal_year_status_allowed" in names
    assert "ck_fiscal_year_label_not_empty" in names
    assert "uq_fiscal_year_org_label" in names
    assert "uq_fiscal_year_org_id" in names
    assert "fk_fiscal_year_organization" in names


def test_fiscal_period_constraint_names_match_migration() -> None:
    names = _constraints(models.FiscalPeriod.__table__)
    assert "ck_fiscal_period_start_before_end" in names
    assert "ck_fiscal_period_sequence_positive" in names
    assert "ck_fiscal_period_status_allowed" in names
    assert "ck_fiscal_period_period_type_allowed" in names
    assert "ck_fiscal_period_label_not_empty" in names
    assert "uq_fiscal_period_year_sequence" in names
    assert "uq_fiscal_period_year_label" in names
    assert "fk_fiscal_period_year_org" in names
    assert "fk_fiscal_period_closed_by" in names
    assert "fk_fiscal_period_reopened_by" in names


def test_no_double_prefixed_check_constraints() -> None:
    for table in (models.FiscalYear.__table__, models.FiscalPeriod.__table__):
        for name in _constraints(table):
            assert "ck_fiscal_year_ck_" not in name
            assert "ck_fiscal_period_ck_" not in name


def test_expected_indexes_present() -> None:
    assert "ix_fiscal_year_org_dates" in _indexes(models.FiscalYear.__table__)
    assert "ix_fiscal_period_org_dates" in _indexes(models.FiscalPeriod.__table__)
