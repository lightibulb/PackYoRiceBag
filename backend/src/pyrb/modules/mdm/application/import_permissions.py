"""P2.5 permission codes. Seeded by migration 0029 (frozen literals there).
Import capabilities are NOT business roles and NOT authorization roles."""

from __future__ import annotations

from typing import Final

GOVERNANCE_READ: Final = "mdm:governance.read"
IMPORTS_READ: Final = "mdm:imports.read"
IMPORTS_CREATE: Final = "mdm:imports.create"
IMPORTS_PREVIEW: Final = "mdm:imports.preview"
IMPORTS_EXECUTE: Final = "mdm:imports.execute"
MASTER_DATA_EXPORT: Final = "mdm:master_data.export"

# Descriptions MUST match migration 0029 (contract test pins both).
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (GOVERNANCE_READ, "Run read-only master-data governance and quality scans."),
    (IMPORTS_READ, "List import jobs and read their validation and result reports."),
    (IMPORTS_CREATE, "Upload a master-data import file and create an import job."),
    (IMPORTS_PREVIEW, "Validate and preview an import job without changing master data."),
    (IMPORTS_EXECUTE, "Approve and execute a previewed import job."),
    (MASTER_DATA_EXPORT, "Export supported master data as CSV within the organization."),
)
