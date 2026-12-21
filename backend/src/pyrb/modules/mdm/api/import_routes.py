"""P2.5 HTTP edge. Thin: parse, delegate, return typed views.

Upload uses a RAW text/csv body, not multipart: python-multipart is not a
verified dependency (P25-04). The size cap is enforced before parsing.

Authorization guards are INLINED in every signature (P22-11).
Export returns a TYPED response carrying the CSV text (P25-21).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.mdm.api import import_schemas as schemas
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import import_queries as queries
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_dto import ImportJobView, ImportTemplateView
from pyrb.modules.mdm.application.import_errors import ImportJobNotFoundError
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/mdm", tags=["mdm"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]
ExportLimit = Annotated[int, Query(ge=1, le=2000)]


def _job(view: ImportJobView) -> schemas.ImportJobResponse:
    return schemas.ImportJobResponse(**view.__dict__)


def _template(view: ImportTemplateView) -> schemas.ImportTemplateResponse:
    return schemas.ImportTemplateResponse(
        entity_type=view.entity_type,
        order=view.order,
        natural_key_field=view.natural_key_field,
        help_text=view.help_text,
        csv_header=view.csv_header,
        fields=[
            schemas.FieldTemplateResponse(
                name=field.name,
                kind=field.kind,
                required=field.required,
                max_length=field.max_length,
                choices=list(field.choices),
                ref_entity=field.ref_entity,
                help_text=field.help_text,
            )
            for field in view.fields
        ],
    )


@router.get("/import-templates", response_model=list[schemas.ImportTemplateResponse])
def list_import_templates(
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_READ))],
) -> list[schemas.ImportTemplateResponse]:
    return [_template(view) for view in queries.list_templates()]


@router.get("/import-templates/{entity_type}", response_model=schemas.ImportTemplateResponse)
def get_import_template(
    entity_type: schemas.ImportEntityType,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_READ))],
) -> schemas.ImportTemplateResponse:
    return _template(queries.get_template(entity_type))


@router.post("/imports", response_model=schemas.ImportJobResponse, status_code=201)
def create_import_job(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_CREATE))],
    entity_type: schemas.ImportEntityType,
    content: Annotated[bytes, Body(media_type="text/csv")],
    file_name: Annotated[str, Query(min_length=1, max_length=255)] = "import.csv",
) -> schemas.ImportJobResponse:
    row = imports.handle_create_import(
        session, context, entity_type=entity_type, file_name=file_name, content=content
    )
    return _job(queries.job_view(row))


@router.get("/imports", response_model=list[schemas.ImportJobResponse])
def list_import_jobs(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_READ))],
    entity_type: schemas.ImportEntityType | None = None,
    status: schemas.ImportStatusFilter | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ImportJobResponse]:
    views = queries.list_jobs(
        session,
        context.org_id,
        entity_type=entity_type,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [_job(view) for view in views]


@router.get("/imports/{job_id}", response_model=schemas.ImportJobResponse)
def get_import_job(
    job_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_READ))],
) -> schemas.ImportJobResponse:
    view = queries.get_job(session, job_id, context.org_id)
    if view is None:
        raise ImportJobNotFoundError()
    return _job(view)


@router.get("/imports/{job_id}/rows", response_model=list[schemas.ImportRowResponse])
def list_import_rows(
    job_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_READ))],
    status: schemas.RowStatusFilter | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.ImportRowResponse]:
    views = queries.list_rows(
        session, context.org_id, job_id, status=status, limit=limit, offset=offset
    )
    return [schemas.ImportRowResponse(**view.__dict__) for view in views]


@router.post("/imports/{job_id}/preview", response_model=schemas.ImportJobResponse)
def preview_import_job(
    job_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_PREVIEW))],
) -> schemas.ImportJobResponse:
    row = imports.handle_preview_import(session, context, job_id=job_id)
    return _job(queries.job_view(row))


@router.post("/imports/{job_id}/approve", response_model=schemas.ImportJobResponse)
def approve_import_job(
    job_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_EXECUTE))],
) -> schemas.ImportJobResponse:
    row = imports.handle_approve_import(session, context, job_id=job_id)
    return _job(queries.job_view(row))


@router.post("/imports/{job_id}/execute", response_model=schemas.ImportJobResponse)
def execute_import_job(
    job_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.IMPORTS_EXECUTE))],
) -> schemas.ImportJobResponse:
    row = imports.handle_execute_import(session, context, job_id=job_id)
    return _job(queries.job_view(row))


@router.get("/governance/findings", response_model=list[schemas.GovernanceFindingResponse])
def list_governance_findings(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.GOVERNANCE_READ))],
    limit: Limit = 200,
) -> list[schemas.GovernanceFindingResponse]:
    views = queries.governance_findings(session, context.org_id, limit=limit)
    return [schemas.GovernanceFindingResponse(**view.__dict__) for view in views]


@router.get(
    "/master-data/export/{entity_type}",
    response_model=schemas.MasterDataExportResponse,
)
def export_master_data(
    entity_type: schemas.ImportEntityType,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.MASTER_DATA_EXPORT))],
    limit: ExportLimit = 2000,
    offset: Offset = 0,
) -> schemas.MasterDataExportResponse:
    view = queries.export_master_data(
        session, context.org_id, entity_type, limit=limit, offset=offset
    )
    imports.handle_record_export(
        session, context, entity_type=view.entity_type, row_count=view.row_count
    )
    return schemas.MasterDataExportResponse(**view.__dict__)


@router.post("/imports/purge-payloads", response_model=schemas.ImportPayloadPurgeResponse)
def purge_import_payloads(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(perms.IMPORTS_RETENTION_MANAGE)),
    ],
    older_than_days: Annotated[int, Query(ge=1, le=3650)],
    limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> schemas.ImportPayloadPurgeResponse:
    """P2RES §4/§7C + D10: dedicated retention privilege; observable counters."""
    outcome = imports.handle_purge_import_payloads(
        session, context, older_than_days=older_than_days, limit=limit
    )
    return schemas.ImportPayloadPurgeResponse(
        older_than_days=older_than_days,
        abandonment_window_days=imports.ABANDONMENT_WINDOW_DAYS,
        purged_count=outcome.rows_purged,
        jobs_examined=outcome.jobs_examined,
        jobs_skipped=outcome.jobs_skipped,
        jobs_affected=outcome.jobs_affected,
        abandoned_jobs_examined=outcome.abandoned_jobs_examined,
        abandoned_jobs_skipped=outcome.abandoned_jobs_skipped,
        abandoned_jobs_expired=outcome.abandoned_jobs_expired,
        abandoned_rows_cleared=outcome.abandoned_rows_cleared,
    )
