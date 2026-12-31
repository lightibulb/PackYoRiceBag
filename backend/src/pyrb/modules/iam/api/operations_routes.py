"""Operations assurance status HTTP edge (read-only, org-scoped)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Final, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.api.dependencies import require_permission
from pyrb.modules.iam.application import operations_status
from pyrb.modules.iam.application.commands import heartbeat as operations_heartbeat
from pyrb.modules.iam.domain.authorization import AuthorizationContext
from pyrb.platform.audit.permissions import AUDIT_EVENTS_READ
from pyrb.platform.db import session_dependency
from pyrb.platform.errors import NotFoundError

RETENTION_HEARTBEAT_PERMISSION: Final = "mdm:imports.retention.manage"

router = APIRouter(prefix="/api/v1/operations", tags=["operations"])
SessionDep = Annotated[SASession, Depends(session_dependency)]


class OperationsCheckResponse(BaseModel):
    key: str
    label: str
    state: str
    fresh_for_hours: int
    policy: dict[str, Any]
    last_action: str | None
    last_outcome: str | None
    last_occurred_at: datetime | None
    age_hours: float | None
    last_actor: str | None
    detail: str | None
    metadata: dict[str, Any] | None


class BranchPostureResponse(BaseModel):
    active_branch_count: int
    mode: str
    warning: bool
    note: str


class RetentionHeartbeatRequest(BaseModel):
    kind: Literal["retention"] = "retention"
    outcome: Literal["success", "failed"]
    detail: str | None = Field(default=None, max_length=500)


class RetentionHeartbeatResponse(BaseModel):
    event_id: uuid.UUID
    kind: str
    outcome: str
    org_id: uuid.UUID


class OperationsStatusResponse(BaseModel):
    generated_at: datetime
    environment: str
    app_version: str
    database: str
    pg_stat_statements: bool
    shared_preload_libraries: str
    retention: OperationsCheckResponse
    backup: OperationsCheckResponse
    restore_drill: OperationsCheckResponse
    ingress: OperationsCheckResponse
    branch_authorization: BranchPostureResponse


def _check_response(view: operations_status.OperationsCheckView) -> OperationsCheckResponse:
    return OperationsCheckResponse(**view.__dict__)


@router.get("/status", response_model=OperationsStatusResponse)
def get_operations_status(
    request: Request,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(AUDIT_EVENTS_READ)),
    ],
) -> OperationsStatusResponse:
    settings = request.app.state.settings
    view = operations_status.get_operations_status(
        session,
        org_id=context.org_id,
        environment=settings.app.environment,
        app_version=settings.app.version,
    )
    return OperationsStatusResponse(
        generated_at=view.generated_at,
        environment=view.environment,
        app_version=view.app_version,
        database=view.database,
        pg_stat_statements=view.pg_stat_statements,
        shared_preload_libraries=view.shared_preload_libraries,
        retention=_check_response(view.retention),
        backup=_check_response(view.backup),
        restore_drill=_check_response(view.restore_drill),
        ingress=_check_response(view.ingress),
        branch_authorization=BranchPostureResponse(
            active_branch_count=view.branch_authorization.active_branch_count,
            mode=view.branch_authorization.mode,
            warning=view.branch_authorization.warning,
            note=view.branch_authorization.note,
        ),
    )


@router.post("/heartbeat", response_model=RetentionHeartbeatResponse, status_code=201)
def record_retention_heartbeat(
    body: RetentionHeartbeatRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(RETENTION_HEARTBEAT_PERMISSION)),
    ],
) -> RetentionHeartbeatResponse:
    """Record a retention run heartbeat for a free scheduled workflow.

    Only the retention kind is accepted here and the route requires the existing
    ``mdm:imports.retention.manage`` capability; backup/restore/ingress evidence
    remains operator/CLI-only so retention automation cannot fabricate it.
    """
    try:
        event_id = operations_heartbeat.record_heartbeat(
            session,
            org_id=context.org_id,
            kind=body.kind,
            outcome=body.outcome,
            detail=body.detail,
        )
    except ValueError as exc:
        raise NotFoundError("Organization not found.") from exc
    return RetentionHeartbeatResponse(
        event_id=event_id,
        kind=body.kind,
        outcome=body.outcome,
        org_id=context.org_id,
    )
