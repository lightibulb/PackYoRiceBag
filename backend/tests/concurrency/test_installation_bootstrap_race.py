# P3: concurrent first-installation attempts — exactly one winner, no extra admins.
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from threading import Barrier, Thread

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from pyrb.config import DatabaseSettings
from pyrb.modules.iam.bootstrap import bootstrap_installation
from pyrb.modules.iam.domain.errors import InstallationAlreadyCompleteError
from pyrb.modules.iam.infrastructure.models import InstallationState, User
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(300)]

BACKEND = Path(__file__).resolve().parents[2]


def test_concurrent_installations_create_exactly_one_admin(privileged_pg_url) -> None:
    name = f"pyrb_install_race_{uuid7().hex[:12]}"
    admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f"CREATE DATABASE {name}"))
    admin.dispose()
    url = privileged_pg_url.rsplit("/", 1)[0] + f"/{name}"
    engine = None
    try:
        env = dict(os.environ, PYRB_DATABASE__URL=url)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        engine = create_database_engine(DatabaseSettings(url=url))
        factory = create_session_factory(engine)
        attempts = 4
        barrier = Barrier(attempts)
        outcomes: list[str] = []
        errors: list[BaseException] = []

        def worker(i):
            try:
                barrier.wait(timeout=30)
                outcomes.append(
                    bootstrap_installation(
                        factory,
                        login_identity=f"race-{i}-{uuid7()}@example.com",
                        password="race-password",
                        display_name="Racer",
                        org_code="RACE",
                        org_name="Race Mill",
                    )
                )
            except BaseException as exc:
                errors.append(exc)

        threads = [Thread(target=worker, args=(i,)) for i in range(attempts)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        assert outcomes.count("installation ready") == 1
        assert len(errors) == attempts - 1
        assert all(isinstance(e, InstallationAlreadyCompleteError) for e in errors)
        verify = factory()
        try:
            state = verify.get(InstallationState, 1)
            assert state is not None
            users = verify.execute(select(User)).scalars().all()
            assert len(users) == 1 and users[0].id == state.admin_user_id
        finally:
            verify.close()
    finally:
        if engine is not None:
            engine.dispose()
        admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(sa.text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        admin.dispose()
