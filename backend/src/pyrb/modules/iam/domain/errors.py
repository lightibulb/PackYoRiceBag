"""IAM authorization error codes (P0.2 D10). Pure subclasses of the platform taxonomy."""

from __future__ import annotations

from pyrb.platform.errors import AppError


class AuthorizationDeniedError(AppError):
    status_code = 403
    code = "iam.forbidden"
    title = "Forbidden"
    safe_detail = "The request is not permitted in this organization."


class MembershipRequiredError(AppError):
    status_code = 403
    code = "iam.membership_required"
    title = "Membership Required"
    safe_detail = "No active membership exists for this organization."


class EscalationDeniedError(AppError):
    status_code = 403
    code = "iam.escalation_denied"
    title = "Privilege Escalation Denied"
    safe_detail = "Cannot grant authority you do not hold in this organization."


class RoleProtectedError(AppError):
    status_code = 409
    code = "iam.role_protected"
    title = "System Role Protected"
    safe_detail = "System roles cannot be modified."


class RoleNotFoundError(AppError):
    status_code = 404
    code = "iam.role_not_found"
    title = "Role Not Found"
    safe_detail = "The role does not exist in this organization."


class UserNotFoundError(AppError):
    status_code = 404
    code = "iam.user_not_found"
    title = "User Not Found"
    safe_detail = "The user does not exist."


class PermissionNotFoundError(AppError):
    status_code = 404
    code = "iam.permission_not_found"
    title = "Permission Not Found"
    safe_detail = "One or more permission identifiers are unknown."


class GrantConflictError(AppError):
    status_code = 409
    code = "iam.grant_conflict"
    title = "Assignment Conflict"
    safe_detail = "The assignment already exists or conflicts with current state."


class SelfLockoutError(AppError):
    status_code = 409
    code = "iam.self_lockout"
    title = "Operation Not Permitted"
    safe_detail = "You cannot deactivate your own account."


class HeartbeatValidationError(AppError, ValueError):
    status_code = 422
    code = "iam.heartbeat_invalid"
    title = "Invalid Heartbeat"
    safe_detail = "The heartbeat kind or outcome is invalid."


class HeartbeatOrganizationNotFoundError(AppError, ValueError):
    status_code = 404
    code = "iam.heartbeat_organization_not_found"
    title = "Organization Not Found"
    safe_detail = "The organization does not exist."


class PlatformAuthorityRequiredError(AppError):
    status_code = 403
    code = "iam.platform_authority_required"
    title = "Platform Authority Required"
    safe_detail = "This operation requires a platform-level capability."


class PlatformGrantProtectedError(AppError):
    status_code = 403
    code = "iam.platform_grant_protected"
    title = "Platform Grant Protected"
    safe_detail = "Platform authority cannot be managed by organization-scoped operations."


class PlatformRevokeReasonRequiredError(AppError):
    status_code = 400
    code = "iam.platform_revoke_reason_required"
    title = "Revoke Reason Required"
    safe_detail = "Revoking platform authority requires a written justification."


class PlatformSelfRevocationError(AppError):
    status_code = 409
    code = "iam.platform_self_revocation"
    title = "Platform Self-Revocation Denied"
    safe_detail = (
        "Platform authority cannot be revoked by its own holder; "
        "another platform administrator must perform this operation."
    )


class PlatformContinuityError(AppError):
    status_code = 409
    code = "iam.platform_continuity_required"
    title = "Platform Continuity Required"
    safe_detail = (
        "At least one active platform administrator must remain; "
        "this operation would remove the last one."
    )


class InstallationAlreadyCompleteError(AppError):
    status_code = 409
    code = "iam.bootstrap_already_installed"
    title = "Installation Already Complete"
    safe_detail = (
        "The installation bootstrap has already run; it cannot create "
        "additional privileged identities."
    )


class BootstrapStateInvalidError(AppError):
    status_code = 409
    code = "iam.bootstrap_state_invalid"
    title = "Bootstrap State Invalid"
    safe_detail = (
        "Existing installation state is inconsistent with the bootstrap "
        "request; see the bootstrap runbook."
    )
