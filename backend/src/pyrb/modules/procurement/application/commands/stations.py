"""Weighbridge station command handlers (P3.2).

One handler = one transaction. Stations are organization/branch scoped master
operational references; deactivation never rewrites historical tickets.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    DuplicateStationCodeError,
    ProcurementInvalidError,
    WeighbridgeStationNotFoundError,
)
from pyrb.modules.procurement.domain.rules import normalize_required_text
from pyrb.modules.procurement.domain.weighbridge_rules import normalize_station_code
from pyrb.modules.procurement.infrastructure.repositories import (
    WeighbridgeStationRepository,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import WeighbridgeStation
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    PROCUREMENT_WEIGHBRIDGE_STATION_ACTIVATED,
    PROCUREMENT_WEIGHBRIDGE_STATION_CREATED,
    PROCUREMENT_WEIGHBRIDGE_STATION_DEACTIVATED,
    PROCUREMENT_WEIGHBRIDGE_STATION_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_DUPLICATE = "uq_weighbridge_station_org_code"


def _resource(station_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="procurement_weighbridge_station", id=str(station_id))


def _audit(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    station: WeighbridgeStation,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "code": station.code,
        "branch_id": str(station.branch_id),
        "is_active": station.is_active,
    }
    if metadata:
        payload.update(metadata)
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=station.organization_id,
            branch_id=station.branch_id,
            resource=_resource(station.id),
            metadata=payload,
        )
    )


def _locked_station(
    session: SASession, context: AuthorizationContext, station_id: uuid.UUID
) -> WeighbridgeStation:
    station = WeighbridgeStationRepository(session).get_for_update(station_id, context.org_id)
    if station is None:
        raise WeighbridgeStationNotFoundError()
    return station


def handle_create_station(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID,
    code: str,
    name: str,
) -> WeighbridgeStation:
    if not context.has(perms.WEIGHBRIDGE_STATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    common.validate_branch(session, org_id, branch_id)
    cleaned_code = normalize_station_code(code)
    cleaned_name = normalize_required_text(name, field="name", max_length=100)
    repo = WeighbridgeStationRepository(session)
    if repo.get_by_code(org_id, cleaned_code) is not None:
        raise DuplicateStationCodeError()
    station = WeighbridgeStation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        code=cleaned_code,
        name=cleaned_name,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(station)
    _audit(
        session,
        context,
        action=PROCUREMENT_WEIGHBRIDGE_STATION_CREATED,
        station=station,
        metadata={"name": cleaned_name},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _DUPLICATE:
            raise DuplicateStationCodeError() from exc
        raise
    return station


def handle_update_station(
    session: SASession,
    context: AuthorizationContext,
    *,
    station_id: uuid.UUID,
    changes: dict[str, Any],
) -> WeighbridgeStation:
    if not context.has(perms.WEIGHBRIDGE_STATIONS_MANAGE):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    allowed = {"name"}
    unknown = set(changes) - allowed
    if unknown:
        raise ProcurementInvalidError(f"Fields not updatable: {sorted(unknown)}")
    station = _locked_station(session, context, station_id)
    changed: list[str] = []
    if "name" in changes:
        cleaned_name = normalize_required_text(changes["name"], field="name", max_length=100)
        if cleaned_name != station.name:
            station.name = cleaned_name
            changed.append("name")
    if not changed:
        return station
    station.updated_by_id = context.user_id
    _audit(
        session,
        context,
        action=PROCUREMENT_WEIGHBRIDGE_STATION_UPDATED,
        station=station,
        metadata={"changed_fields": sorted(changed)},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise exc
    return station


def handle_set_station_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    station_id: uuid.UUID,
    active: bool,
) -> WeighbridgeStation:
    if not context.has(perms.WEIGHBRIDGE_STATIONS_MANAGE):
        raise AuthorizationDeniedError()
    common.require_org_write(session, context)
    station = _locked_station(session, context, station_id)
    if station.is_active is active:
        return station
    station.is_active = active
    station.updated_by_id = context.user_id
    _audit(
        session,
        context,
        action=(
            PROCUREMENT_WEIGHBRIDGE_STATION_ACTIVATED
            if active
            else PROCUREMENT_WEIGHBRIDGE_STATION_DEACTIVATED
        ),
        station=station,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise exc
    return station
