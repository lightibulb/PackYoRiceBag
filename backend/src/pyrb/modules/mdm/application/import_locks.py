"""Import execution mutex with PROVABLE physical-connection ownership (F1).

The previous design acquired a SESSION-level advisory lock through the work
Session. Delegated command handlers commit, and a SQLAlchemy commit returns the
checked-out Connection to the pool. PostgreSQL advisory locks belong to the
PHYSICAL session, so:
  * the lock stayed on a pooled connection,
  * unlock ran on a different connection and returned False,
  * a later Session reusing that pooled connection could re-acquire the SAME
    key (advisory locks are re-entrant per physical session) and BYPASS the mutex.

Correct design: a DEDICATED connection is checked out for the entire lock
lifetime and is the only connection that acquires and releases it. The work
Session may use any other connection; the lock is a mutex, not a transaction
participant. AUTOCOMMIT avoids holding an idle-in-transaction snapshot for the
whole import.

Key space: PostgreSQL advisory keys are 64-bit. A UUID is 128-bit, so NO mapping
can be mathematically unique. A stable SHA-256 derivation is used; a collision
produces a spurious ImportBusy (fail-closed), never a bypass. The job-row
FOR UPDATE + status transition remains the state backstop.

If unlock does not return True, the connection is INVALIDATED so it is discarded
rather than returned to the pool holding a stale lock.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.application.import_errors import (
    ImportBusyError,
    ImportLockOwnershipError,
)

LOCK_NAMESPACE = "mdm.import_job"


def advisory_key(job_id: uuid.UUID) -> int:
    """Stable signed 64-bit key. Collisions fail closed (spurious busy)."""
    digest = hashlib.sha256(f"{LOCK_NAMESPACE}:{job_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


@dataclass(frozen=True)
class LockHandle:
    job_id: uuid.UUID
    key: int
    backend_pid: int


@contextmanager
def import_job_lock(session: SASession, job_id: uuid.UUID) -> Iterator[LockHandle]:
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise ImportLockOwnershipError("Import execution requires an Engine-bound session.")
    connection = bind.connect().execution_options(isolation_level="AUTOCOMMIT")
    acquired = False
    poisoned = False
    try:
        pid = int(connection.execute(text("SELECT pg_backend_pid()")).scalar_one())
        key = advisory_key(job_id)
        acquired = bool(
            connection.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar_one()
        )
        if not acquired:
            raise ImportBusyError()
        yield LockHandle(job_id=job_id, key=key, backend_pid=pid)
    finally:
        if acquired:
            try:
                released = bool(
                    connection.execute(
                        text("SELECT pg_advisory_unlock(:k)"), {"k": key}
                    ).scalar_one()
                )
            except Exception:
                poisoned = True
                connection.invalidate()
                connection.close()
                raise
            if not released:
                poisoned = True
                connection.invalidate()
                connection.close()
                raise ImportLockOwnershipError(
                    "Advisory lock was not owned by the releasing connection."
                )
        if not poisoned:
            connection.close()
