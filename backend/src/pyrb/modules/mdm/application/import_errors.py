"""P2.5 governance/import error taxonomy. Pure AppError subclasses.

Only statuses in the approved architecture set are used (test_error_taxonomy).
A foreign job is indistinguishable from a missing one.
"""

from __future__ import annotations

from pyrb.platform.errors import AppError


class ImportJobNotFoundError(AppError):
    status_code = 404
    code = "mdm.import_job_not_found"
    title = "Import Job Not Found"
    safe_detail = "The import job does not exist in this organization."


class ImportEntityTypeInvalidError(AppError):
    status_code = 422
    code = "mdm.import_entity_type_invalid"
    title = "Unsupported Import Entity Type"
    safe_detail = "The entity type is not in the supported import catalogue."


class ImportFileInvalidError(AppError):
    status_code = 422
    code = "mdm.import_file_invalid"
    title = "Invalid Import File"
    safe_detail = "The file is not a well-formed CSV within the supported limits."


class ImportFileTooLargeError(AppError):
    status_code = 422
    code = "mdm.import_file_too_large"
    title = "Import File Too Large"
    safe_detail = "The file exceeds the maximum supported size."


class ImportHeaderInvalidError(AppError):
    status_code = 422
    code = "mdm.import_header_invalid"
    title = "Invalid Import Header"
    safe_detail = "The header row contains unknown, duplicate or protected columns."


class ImportStateError(AppError):
    status_code = 409
    code = "mdm.import_state_invalid"
    title = "Invalid Import Job State"
    safe_detail = "The job is not in a state that permits this operation."


class ImportBlockedError(AppError):
    status_code = 409
    code = "mdm.import_blocked"
    title = "Import Has Blocking Errors"
    safe_detail = "Resolve every blocking row error before approving the job."


class ImportBusyError(AppError):
    status_code = 409
    code = "mdm.import_busy"
    title = "Import Already Running"
    safe_detail = "Another execution holds this job; retry after it finishes."


class ImportLockOwnershipError(AppError):
    status_code = 409
    code = "mdm.import_lock_ownership"
    title = "Import Lock Ownership Inconsistent"
    safe_detail = "The execution lock could not be released safely; retry the job."


class GovernanceEntityTypeInvalidError(AppError):
    status_code = 422
    code = "mdm.governance_entity_type_invalid"
    title = "Unsupported Governance Entity Type"
    safe_detail = "The entity type is not supported for this governance operation."
