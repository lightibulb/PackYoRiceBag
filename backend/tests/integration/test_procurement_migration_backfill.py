"""Migration 0052: backfill pre-0047 numeric discrepancy value_kind."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
import sqlalchemy as sa

pytestmark = [pytest.mark.db, pytest.mark.legacy_upgrade, pytest.mark.timeout(300)]
BACKEND = Path(__file__).resolve().parents[2]


def _alembic(url: str, *args: str) -> None:
    env = dict(os.environ, PYRB_DATABASE__URL=url)
    subprocess.run(  # noqa: S603 - fixed interpreter, no shell, no untrusted input
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


@contextmanager
def _scratch_database(privileged_pg_url: str):
    name = f"pyrb_0052_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    url = privileged_pg_url.rsplit("/", 1)[0] + f"/{name}"
    try:
        yield url
    finally:
        admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind(
    privileged_pg_url,
) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "0051")
        engine = sa.create_engine(url)
        ids = {
            key: str(uuid.uuid4())
            for key in (
                "user",
                "org",
                "branch",
                "supplier",
                "po",
                "reconciliation",
                "calculation",
                "discrepancy",
            )
        }
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO iam.user "
                    "(id, login_identity, password_hash, display_name, is_active) "
                    "VALUES (:id, :li, 'x', 'U', true)"
                ),
                {"id": ids["user"], "li": f"m0052-{ids['user']}@example.com"},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO org.organization (id, code, name) "
                    "VALUES (:id, 'M0052', 'M0052 Org')"
                ),
                {"id": ids["org"]},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO org.branch (id, organization_id, code, name) "
                    "VALUES (:id, :org, 'B1', 'Branch')"
                ),
                {"id": ids["branch"], "org": ids["org"]},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO mdm.party "
                    "(id, organization_id, party_type, display_name, "
                    " display_name_normalized, created_by_id, updated_by_id) "
                    "VALUES (:id, :org, 'organization', 'Supplier', 'supplier', :u, :u)"
                ),
                {"id": ids["supplier"], "org": ids["org"], "u": ids["user"]},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO procurement.purchase_order "
                    "(id, organization_id, branch_id, order_number, supplier_party_id, "
                    " order_date, currency, created_by_id, updated_by_id) "
                    "VALUES (:id, :org, :branch, 'PO-M0052', :supplier, CURRENT_DATE, "
                    " 'PKR', :u, :u)"
                ),
                {
                    "id": ids["po"],
                    "org": ids["org"],
                    "branch": ids["branch"],
                    "supplier": ids["supplier"],
                    "u": ids["user"],
                },
            )
            conn.execute(
                sa.text(
                    "INSERT INTO procurement.reconciliation "
                    "(id, organization_id, branch_id, reconciliation_number, scope_type, "
                    " supplier_party_id, purchase_order_id, currency, status, "
                    " reconciliation_date, created_by_id, updated_by_id) "
                    "VALUES (:id, :org, :branch, 'REC-M0052', 'purchase_order', :supplier, "
                    " :po, 'PKR', 'draft', CURRENT_DATE, :u, :u)"
                ),
                {
                    "id": ids["reconciliation"],
                    "org": ids["org"],
                    "branch": ids["branch"],
                    "supplier": ids["supplier"],
                    "po": ids["po"],
                    "u": ids["user"],
                },
            )
            conn.execute(
                sa.text(
                    "INSERT INTO procurement.reconciliation_calculation "
                    "(id, organization_id, branch_id, reconciliation_id, version_no, "
                    " supplier_party_id, purchase_order_id, currency, source_fingerprint, "
                    " gross_commercial_amount, approved_adjustment_amount, "
                    " proposed_payable_amount, source_snapshot, calculated_at, "
                    " calculated_by_id) "
                    "VALUES (:id, :org, :branch, :rec, 1, :supplier, :po, 'PKR', :fp, "
                    " 0, 0, 0, '{}'::jsonb, now(), :u)"
                ),
                {
                    "id": ids["calculation"],
                    "org": ids["org"],
                    "branch": ids["branch"],
                    "rec": ids["reconciliation"],
                    "supplier": ids["supplier"],
                    "po": ids["po"],
                    "fp": "a" * 64,
                    "u": ids["user"],
                },
            )
            conn.execute(
                sa.text(
                    "INSERT INTO procurement.reconciliation_discrepancy "
                    "(id, organization_id, branch_id, reconciliation_id, calculation_id, "
                    " discrepancy_key, discrepancy_type, severity, description, "
                    " expected_value, actual_value, difference, value_unit, value_kind, "
                    " status, version) "
                    "VALUES (:id, :org, :branch, :rec, :calc, 'legacy-numeric', "
                    " 'under_receipt', 'warning', 'Legacy discrepancy', '100.000', "
                    " '50.000', '50.000', 'KG', 'text', 'open', 0)"
                ),
                {
                    "id": ids["discrepancy"],
                    "org": ids["org"],
                    "branch": ids["branch"],
                    "rec": ids["reconciliation"],
                    "calc": ids["calculation"],
                },
            )
        engine.dispose()

        _alembic(url, "upgrade", "0052")
        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                value_kind = conn.execute(
                    sa.text(
                        "SELECT value_kind FROM procurement.reconciliation_discrepancy "
                        "WHERE id = :id"
                    ),
                    {"id": ids["discrepancy"]},
                ).scalar_one()
                assert value_kind == "numeric"
                assert (
                    conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == "0052"
                )
        finally:
            engine.dispose()
