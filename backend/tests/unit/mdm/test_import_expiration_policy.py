# D10 pure policy constants. No database.
from __future__ import annotations

from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.infrastructure.import_repositories import ABANDONABLE_JOB_STATUSES
from pyrb.platform.audit.catalogue import MDM_IMPORT_EXPIRED


def test_abandoned_import_window_is_the_owner_approved_90_days() -> None:
    assert imports.ABANDONMENT_WINDOW_DAYS == 90


def test_only_pre_approval_jobs_are_abandonable() -> None:
    assert ABANDONABLE_JOB_STATUSES == ("uploaded", "preview_ready")


def test_expiration_has_a_catalogued_audit_action() -> None:
    assert MDM_IMPORT_EXPIRED == "mdm.import.expired"
