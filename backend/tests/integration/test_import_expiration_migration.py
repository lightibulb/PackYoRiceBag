"""D10 migration 0035: explicit expired import-job state.

Fresh and populated schemas are both proven on real PostgreSQL. The populated
path starts at 0034, inserts one job of every pre-0035 status plus row payloads,
upgrades to head, and verifies existing rows are preserved unchanged before
exercising the new allowed/denied transitions.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

pytestmark = [pytest.mark.db, pytest.mark.legacy_upgrade, pytest.mark.timeout(300)]

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"
STATUSES = (
    "uploaded",
    "preview_ready",
    "validation_failed",
    "approved",
    "processing",
    "completed",
    "completed_with_errors",
    "failed",
)


def _head_revision() -> str:
    return sorted(path.name.split("_", 1)[0] for path in VERSIONS.glob("0*.py"))[-1]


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
    name = f"pyrb_d10_upgrade_{uuid.uuid4().hex[:12]}"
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


def _seed_base(conn) -> tuple[str, str]:
    user_id = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    conn.execute(
        sa.text(
            "INSERT INTO iam.user "
            "(id, login_identity, password_hash, display_name, is_active) "
            "VALUES (:id, :li, 'x', 'D10', true)"
        ),
        {"id": user_id, "li": f"d10-{user_id}@example.com"},
    )
    conn.execute(
        sa.text("INSERT INTO org.organization (id, code, name) VALUES (:id, :code, 'D10 Org')"),
        {"id": org_id, "code": f"D10{uuid.uuid4().hex[:10].upper()}"},
    )
    return user_id, org_id


def _insert_job(conn, user_id: str, org_id: str, status: str) -> str:
    job_id = str(uuid.uuid4())
    previewed = status not in {"uploaded", "preview_ready", "validation_failed"}
    conn.execute(
        sa.text(
            "INSERT INTO mdm.import_job "
            "(id, organization_id, entity_type, mode, status, file_name, "
            " file_sha256, byte_size, row_count, previewed_at, created_by_id) "
            "VALUES (:id, :org, 'unit', 'create_only', :status, 'd10.csv', "
            "        :sha, 10, 1, :previewed, :user)"
        ),
        {
            "id": job_id,
            "org": org_id,
            "status": status,
            "sha": "a" * 64,
            "previewed": datetime.now(UTC) if previewed else None,
            "user": user_id,
        },
    )
    return job_id


def _insert_payload_row(conn, org_id: str, job_id: str, payload: dict) -> str:
    row_id = str(uuid.uuid4())
    conn.execute(
        sa.text(
            "INSERT INTO mdm.import_row "
            "(id, organization_id, job_id, row_number, natural_key, status, payload) "
            "VALUES (:id, :org, :job, 1, 'K', 'pending', CAST(:payload AS jsonb))"
        ),
        {"id": row_id, "org": org_id, "job": job_id, "payload": json.dumps(payload)},
    )
    return row_id


def _assert_status_change(url: str, job_id: str, target: str, allowed: bool) -> None:
    engine = sa.create_engine(url)
    try:
        if allowed:
            with engine.begin() as conn:
                conn.execute(
                    sa.text("UPDATE mdm.import_job SET status = :s WHERE id = :i"),
                    {"s": target, "i": job_id},
                )
            return
        with pytest.raises(sa.exc.DBAPIError) as caught, engine.begin() as conn:
            conn.execute(
                sa.text("UPDATE mdm.import_job SET status = :s WHERE id = :i"),
                {"s": target, "i": job_id},
            )
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    finally:
        engine.dispose()


def test_fresh_database_head_has_real_expired_state(privileged_pg_url) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "head")
        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                assert (
                    conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == _head_revision()
                )
                definition = conn.execute(
                    sa.text(
                        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                        "WHERE conname = 'ck_import_job_status_allowed'"
                    )
                ).scalar_one()
                assert "'expired'" in definition
            with engine.begin() as conn:
                user_id, org_id = _seed_base(conn)
                job_id = _insert_job(conn, user_id, org_id, "uploaded")
        finally:
            engine.dispose()
        _assert_status_change(url, job_id, "expired", allowed=True)
        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                assert (
                    conn.execute(
                        sa.text("SELECT status FROM mdm.import_job WHERE id = :i"),
                        {"i": job_id},
                    ).scalar_one()
                    == "expired"
                )
        finally:
            engine.dispose()


def test_populated_0034_upgrades_to_head_preserving_data(privileged_pg_url) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "0034")
        engine = sa.create_engine(url)
        jobs: dict[str, str] = {}
        rows: dict[str, tuple[str, dict]] = {}
        with engine.begin() as conn:
            user_id, org_id = _seed_base(conn)
            for status in STATUSES:
                jobs[status] = _insert_job(conn, user_id, org_id, status)
            for status in ("uploaded", "preview_ready"):
                payload = {"headers": ["code"], "cells": ["PRESERVE"]}
                rows[status] = (
                    _insert_payload_row(conn, org_id, jobs[status], payload),
                    payload,
                )
        engine.dispose()

        _alembic(url, "upgrade", "head")
        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                assert (
                    conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == _head_revision()
                )
                for status, job_id in jobs.items():
                    stored = conn.execute(
                        sa.text(
                            "SELECT status, file_name, byte_size, created_by_id::text "
                            "FROM mdm.import_job WHERE id = :i"
                        ),
                        {"i": job_id},
                    ).one()
                    assert tuple(stored) == (status, "d10.csv", 10, user_id)
                for row_id, payload in rows.values():
                    stored = conn.execute(
                        sa.text("SELECT status, payload FROM mdm.import_row WHERE id = :i"),
                        {"i": row_id},
                    ).one()
                    assert stored[0] == "pending"
                    assert stored[1] == payload
        finally:
            engine.dispose()

        # Populated data now obeys the new transition graph.
        for status in ("uploaded", "preview_ready"):
            _assert_status_change(url, jobs[status], "expired", allowed=True)
        for status in (
            "validation_failed",
            "approved",
            "processing",
            "completed",
            "completed_with_errors",
            "failed",
        ):
            _assert_status_change(url, jobs[status], "expired", allowed=False)
        # expired is terminal, and an unknown status is still rejected.
        _assert_status_change(url, jobs["uploaded"], "approved", allowed=False)
        engine = sa.create_engine(url)
        try:
            with pytest.raises(sa.exc.DBAPIError) as caught, engine.begin() as conn:
                conn.execute(
                    sa.text("UPDATE mdm.import_job SET status = 'bogus' WHERE id = :i"),
                    {"i": jobs["validation_failed"]},
                )
            assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        finally:
            engine.dispose()


def test_populated_0035_downgrade_to_0034_fails_atomically_with_expired_job(
    privileged_pg_url,
) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "0035")
        engine = sa.create_engine(url)
        try:
            with engine.begin() as conn:
                user_id, org_id = _seed_base(conn)
                job_id = _insert_job(conn, user_id, org_id, "uploaded")
                conn.execute(
                    sa.text("UPDATE mdm.import_job SET status = 'expired' WHERE id = :i"),
                    {"i": job_id},
                )
        finally:
            engine.dispose()

        with pytest.raises(subprocess.CalledProcessError) as caught:
            _alembic(url, "downgrade", "0034")
        assert "ck_import_job_status_allowed" in caught.value.stderr

        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                assert (
                    conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == "0035"
                )
                assert (
                    conn.execute(
                        sa.text("SELECT status FROM mdm.import_job WHERE id = :i"),
                        {"i": job_id},
                    ).scalar_one()
                    == "expired"
                )
        finally:
            engine.dispose()
