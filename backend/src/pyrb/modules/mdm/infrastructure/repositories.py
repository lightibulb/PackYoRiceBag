"""mdm repositories. Named-intent, org-scoped, NEVER committing (P0.1 rule 22).

Locking (ADR-009): single-table key FOR UPDATE with populate_existing=True and
post-lock predicate re-check. Canonical order: org.organization (via
require_active_organization) -> mdm.party -> child row. Writes mutate loaded
ORM objects, never Core UPDATE/DELETE (P11C-06 identity-map lesson).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, exists, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.infrastructure.models import (
    Party,
    PartyAddress,
    PartyContact,
    PartyRole,
)

SORT_COLUMNS = {"display_name": Party.display_name, "created_at": Party.created_at}


def escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PartyRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, party_id: uuid.UUID, org_id: uuid.UUID) -> Party | None:
        stmt = select(Party).where(Party.id == party_id, Party.organization_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, party_id: uuid.UUID, org_id: uuid.UUID) -> Party | None:
        stmt = (
            select(Party)
            .where(Party.id == party_id, Party.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def find_by_normalized_name(
        self, org_id: uuid.UUID, name_key: str, *, limit: int = 5
    ) -> list[Party]:
        stmt = (
            select(Party)
            .where(
                Party.organization_id == org_id,
                Party.display_name_normalized == name_key,
            )
            .order_by(Party.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_by_registration(
        self, org_id: uuid.UUID, registration_number: str, *, limit: int = 5
    ) -> list[Party]:
        stmt = (
            select(Party)
            .where(
                Party.organization_id == org_id,
                Party.registration_number == registration_number,
            )
            .order_by(Party.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        q: str | None,
        party_type: str | None,
        status: str | None,
        role_code: str | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> list[Party]:
        stmt: Select[Any] = select(Party).where(Party.organization_id == org_id)
        if q is not None:
            stmt = stmt.where(Party.display_name.ilike(f"%{escape_like(q)}%", escape="\\"))
        if party_type is not None:
            stmt = stmt.where(Party.party_type == party_type)
        if status is not None:
            stmt = stmt.where(Party.status == status)
        if role_code is not None:
            stmt = stmt.where(
                exists().where(
                    PartyRole.party_id == Party.id,
                    PartyRole.role_code == role_code,
                    PartyRole.is_active.is_(True),
                )
            )
        column = SORT_COLUMNS[sort_by]
        ordering = column.desc() if descending else column.asc()
        stmt = stmt.order_by(ordering, Party.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, party: Party) -> None:
        self._session.add(party)


class PartyRoleRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_by_code(self, party_id: uuid.UUID, role_code: str) -> PartyRole | None:
        stmt = select(PartyRole).where(
            PartyRole.party_id == party_id, PartyRole.role_code == role_code
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_in_party(
        self, assignment_id: uuid.UUID, party_id: uuid.UUID, org_id: uuid.UUID
    ) -> PartyRole | None:
        stmt = select(PartyRole).where(
            PartyRole.id == assignment_id,
            PartyRole.party_id == party_id,
            PartyRole.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, assignment_id: uuid.UUID) -> PartyRole | None:
        stmt = (
            select(PartyRole)
            .where(PartyRole.id == assignment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_party(self, party_id: uuid.UUID) -> list[PartyRole]:
        stmt = select(PartyRole).where(PartyRole.party_id == party_id).order_by(PartyRole.role_code)
        return list(self._session.execute(stmt).scalars().all())

    def has_active(self, party_id: uuid.UUID, role_code: str) -> bool:
        stmt = (
            select(PartyRole.id)
            .where(
                PartyRole.party_id == party_id,
                PartyRole.role_code == role_code,
                PartyRole.is_active.is_(True),
            )
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def add(self, role: PartyRole) -> None:
        self._session.add(role)


class PartyContactRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_party(
        self, contact_id: uuid.UUID, party_id: uuid.UUID, org_id: uuid.UUID
    ) -> PartyContact | None:
        stmt = select(PartyContact).where(
            PartyContact.id == contact_id,
            PartyContact.party_id == party_id,
            PartyContact.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, contact_id: uuid.UUID) -> PartyContact | None:
        stmt = (
            select(PartyContact)
            .where(PartyContact.id == contact_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_party(
        self, party_id: uuid.UUID, org_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[PartyContact]:
        stmt = (
            select(PartyContact)
            .where(
                PartyContact.party_id == party_id,
                PartyContact.organization_id == org_id,
            )
            .order_by(PartyContact.created_at, PartyContact.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def has_active(self, party_id: uuid.UUID) -> bool:
        stmt = (
            select(PartyContact.id)
            .where(PartyContact.party_id == party_id, PartyContact.is_active.is_(True))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def active_primaries_for_update(self, party_id: uuid.UUID) -> list[PartyContact]:
        stmt = (
            select(PartyContact)
            .where(
                PartyContact.party_id == party_id,
                PartyContact.is_primary.is_(True),
                PartyContact.is_active.is_(True),
            )
            .order_by(PartyContact.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_by_phone(
        self, org_id: uuid.UUID, phone_normalized: str, *, limit: int = 5
    ) -> list[PartyContact]:
        stmt = (
            select(PartyContact)
            .where(
                PartyContact.organization_id == org_id,
                PartyContact.phone_normalized == phone_normalized,
                PartyContact.is_active.is_(True),
            )
            .order_by(PartyContact.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_by_email(self, org_id: uuid.UUID, email: str, *, limit: int = 5) -> list[PartyContact]:
        stmt = (
            select(PartyContact)
            .where(
                PartyContact.organization_id == org_id,
                PartyContact.email == email,
                PartyContact.is_active.is_(True),
            )
            .order_by(PartyContact.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, contact: PartyContact) -> None:
        self._session.add(contact)


class PartyAddressRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_party(
        self, address_id: uuid.UUID, party_id: uuid.UUID, org_id: uuid.UUID
    ) -> PartyAddress | None:
        stmt = select(PartyAddress).where(
            PartyAddress.id == address_id,
            PartyAddress.party_id == party_id,
            PartyAddress.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, address_id: uuid.UUID) -> PartyAddress | None:
        stmt = (
            select(PartyAddress)
            .where(PartyAddress.id == address_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_party(
        self, party_id: uuid.UUID, org_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[PartyAddress]:
        stmt = (
            select(PartyAddress)
            .where(
                PartyAddress.party_id == party_id,
                PartyAddress.organization_id == org_id,
            )
            .order_by(PartyAddress.created_at, PartyAddress.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def has_active(self, party_id: uuid.UUID) -> bool:
        stmt = (
            select(PartyAddress.id)
            .where(PartyAddress.party_id == party_id, PartyAddress.is_active.is_(True))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def active_primaries_for_update(self, party_id: uuid.UUID) -> list[PartyAddress]:
        stmt = (
            select(PartyAddress)
            .where(
                PartyAddress.party_id == party_id,
                PartyAddress.is_primary.is_(True),
                PartyAddress.is_active.is_(True),
            )
            .order_by(PartyAddress.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, address: PartyAddress) -> None:
        self._session.add(address)
