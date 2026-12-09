"""Organization creation service (Batch I, ADR-026).

org owns org.organization. Foreign callers (including the IAM bootstrap CLI) use
this service instead of inserting org rows themselves. NEVER commits: the calling
command handler owns the transaction.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.infrastructure.models import Organization
from pyrb.modules.org.infrastructure.repositories import OrganizationRepository
from pyrb.platform.ids import uuid7


def find_organization_id_by_code(session: SASession, code: str) -> uuid.UUID | None:
    org = OrganizationRepository(session).find_by_code(code)
    return None if org is None else org.id


def create_organization(session: SASession, *, code: str, name: str) -> uuid.UUID:
    org = Organization(id=uuid7(), code=code, name=name, status="active")
    OrganizationRepository(session).add(org)
    session.flush()
    return org.id
