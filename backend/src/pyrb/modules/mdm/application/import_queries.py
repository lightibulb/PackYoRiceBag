"""P2.5 read services. Governance scans and exports are READ-ONLY; the export
egress event is audited by the command boundary, not here.

mypy: export values arrive as object (JSONB / Decimal / str / bool / None), so
the options list is narrowed with isinstance before it is iterated.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.application.import_dto import (
    ExportView,
    FieldTemplateView,
    GovernanceFindingView,
    ImportJobView,
    ImportRowView,
    ImportTemplateView,
)
from pyrb.modules.mdm.application.import_errors import (
    GovernanceEntityTypeInvalidError,
    ImportEntityTypeInvalidError,
    ImportJobNotFoundError,
)
from pyrb.modules.mdm.application.import_registry import (
    ENTITY_TYPES,
    KIND_BOOL,
    KIND_CODE_LIST,
    SPECS_BY_TYPE,
    EntitySpec,
)
from pyrb.modules.mdm.application.import_rules import render_csv
from pyrb.modules.mdm.infrastructure.governance_repositories import GovernanceRepository
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.mdm.infrastructure.import_repositories import (
    ImportJobRepository,
    ImportRowRepository,
)

MAX_FINDINGS_PER_CHECK = 200


def require_spec(entity_type: str) -> EntitySpec:
    if entity_type not in ENTITY_TYPES:
        raise ImportEntityTypeInvalidError()
    return SPECS_BY_TYPE[entity_type]


def job_view(row: ImportJob) -> ImportJobView:
    return ImportJobView(
        id=row.id,
        entity_type=row.entity_type,
        mode=row.mode,
        status=row.status,
        file_name=row.file_name,
        file_sha256=row.file_sha256,
        byte_size=row.byte_size,
        row_count=row.row_count,
        created_count=row.created_count,
        failed_count=row.failed_count,
        blocked_count=row.blocked_count,
        exists_count=row.exists_count,
        warning_count=row.warning_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
        previewed_at=row.previewed_at,
        approved_at=row.approved_at,
        executed_at=row.executed_at,
        completed_at=row.completed_at,
    )


def row_view(row: ImportRow) -> ImportRowView:
    return ImportRowView(
        id=row.id,
        row_number=row.row_number,
        natural_key=row.natural_key,
        status=row.status,
        entity_id=row.entity_id,
        error_code=row.error_code,
        error_field=row.error_field,
        error_detail=row.error_detail,
        warning_detail=row.warning_detail,
    )


def get_job(session: SASession, job_id: uuid.UUID, org_id: uuid.UUID) -> ImportJobView | None:
    row = ImportJobRepository(session).get_in_org(job_id, org_id)
    return None if row is None else job_view(row)


def list_jobs(
    session: SASession,
    org_id: uuid.UUID,
    *,
    entity_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ImportJobView]:
    if entity_type is not None:
        require_spec(entity_type)
    rows = ImportJobRepository(session).list_in_org(
        org_id, entity_type=entity_type, status=status, limit=limit, offset=offset
    )
    return [job_view(row) for row in rows]


def list_rows(
    session: SASession,
    org_id: uuid.UUID,
    job_id: uuid.UUID,
    *,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ImportRowView]:
    if ImportJobRepository(session).get_in_org(job_id, org_id) is None:
        raise ImportJobNotFoundError()
    rows = ImportRowRepository(session).list_for_job(
        job_id, org_id, status=status, limit=limit, offset=offset
    )
    return [row_view(row) for row in rows]


def list_templates() -> list[ImportTemplateView]:
    out: list[ImportTemplateView] = []
    for spec in sorted(SPECS_BY_TYPE.values(), key=lambda s: s.order):
        out.append(
            ImportTemplateView(
                entity_type=spec.entity_type,
                order=spec.order,
                natural_key_field=spec.natural_key_field,
                help_text=spec.help_text,
                csv_header=",".join(spec.headers),
                fields=tuple(
                    FieldTemplateView(
                        name=field.name,
                        kind=field.kind,
                        required=field.required,
                        max_length=field.max_length,
                        choices=field.choices,
                        ref_entity=field.ref_entity,
                        help_text=field.help_text,
                    )
                    for field in spec.fields
                ),
            )
        )
    return out


def get_template(entity_type: str) -> ImportTemplateView:
    require_spec(entity_type)
    return next(view for view in list_templates() if view.entity_type == entity_type)


def governance_findings(
    session: SASession, org_id: uuid.UUID, *, limit: int = MAX_FINDINGS_PER_CHECK
) -> list[GovernanceFindingView]:
    """Bounded, tenant-scoped, read-only quality scan. Advisory only: it never
    merges, deletes or mutates anything."""
    repo = GovernanceRepository(session)
    bound = min(limit, MAX_FINDINGS_PER_CHECK)
    out: list[GovernanceFindingView] = []
    for party in repo.duplicate_party_names(org_id, bound):
        out.append(
            GovernanceFindingView(
                "party",
                party.id,
                party.display_name,
                "duplicate_name",
                "warning",
                "Another party shares this normalized display name. Verify identity.",
            )
        )
    for product in repo.duplicate_product_names(org_id, bound):
        out.append(
            GovernanceFindingView(
                "product",
                product.id,
                product.code,
                "duplicate_name",
                "warning",
                "Another product shares this normalized name. Verify identity.",
            )
        )
    for product, category in repo.products_on_inactive_category(org_id, bound):
        out.append(
            GovernanceFindingView(
                "product",
                product.id,
                product.code,
                "inactive_category",
                "error",
                f"Active product references inactive category {category.code}.",
            )
        )
    for assignment, unit in repo.assignments_on_inactive_unit(org_id, bound):
        out.append(
            GovernanceFindingView(
                "product_unit",
                assignment.id,
                unit.code,
                "inactive_unit",
                "error",
                f"Active assignment references inactive unit {unit.code}.",
            )
        )
    for product in repo.active_products_without_unit(org_id, bound):
        out.append(
            GovernanceFindingView(
                "product",
                product.id,
                product.code,
                "missing_base_unit",
                "warning",
                "Active product has no active unit assignment; assign a base unit.",
            )
        )
    for party in repo.active_parties_without_role(org_id, bound):
        out.append(
            GovernanceFindingView(
                "party",
                party.id,
                party.display_name,
                "missing_role",
                "info",
                "Active party has no active business role.",
            )
        )
    return out


def export_master_data(
    session: SASession,
    org_id: uuid.UUID,
    entity_type: str,
    *,
    limit: int,
    offset: int,
) -> ExportView:
    if entity_type not in ENTITY_TYPES:
        raise GovernanceEntityTypeInvalidError()
    spec = SPECS_BY_TYPE[entity_type]
    raw = GovernanceRepository(session).export_rows(org_id, entity_type, limit, offset)
    rows: list[tuple[object, ...]] = []
    for record in raw:
        cells: list[object] = []
        for field, value in zip(spec.fields, record, strict=True):
            if field.kind == KIND_CODE_LIST:
                if isinstance(value, list):
                    codes = [str(item.get("code", "")) for item in value if isinstance(item, dict)]
                    cells.append("|".join(codes))
                else:
                    cells.append("")
            elif field.kind == KIND_BOOL:
                cells.append("" if value is None else ("true" if value else "false"))
            else:
                cells.append("" if value is None else value)
        rows.append(tuple(cells))
    return ExportView(
        entity_type=entity_type,
        file_name=f"{entity_type}.csv",
        row_count=len(rows),
        csv_text=render_csv(spec.headers, rows),
    )
