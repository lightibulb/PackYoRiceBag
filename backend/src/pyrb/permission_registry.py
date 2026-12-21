"""Authoritative permission registry and bootstrap authorization policies.

Lives at the composition root (pyrb/), NOT in platform/, because platform must never
import business modules (P0.2 D6). main.py already composes every module; this does
the same for permission definitions.

Each module OWNS its catalogue. This module only aggregates and classifies.

Classification is by CODE PREFIX, matching iam.application.permissions.is_platform_code
and the organization resolver's exclusion filter. It is deliberately NOT by owning
module: config owns two iam:platform.* capabilities.

The frozen IAM CATALOGUE is imported, never mutated: migration 0003 iterates it, so
changing it would alter historical replay (audit finding R6).
"""

from __future__ import annotations

from typing import Final

from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.fiscal.application import permissions as fiscal_perms
from pyrb.modules.iam.application.permissions import (
    BRANCH_CATALOGUE,
    CATALOGUE,
    PLATFORM_CATALOGUE,
    PLATFORM_GRANT_CATALOGUE,
    is_platform_code,
)
from pyrb.modules.mdm.application import import_permissions as mdm_import_perms
from pyrb.modules.mdm.application import permissions as mdm_perms
from pyrb.modules.mdm.application import product_permissions as mdm_product_perms
from pyrb.modules.mdm.application import uom_permissions as mdm_uom_perms
from pyrb.modules.org.application import location_permissions as org_loc_perms
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.procurement.application import permissions as procurement_perms
from pyrb.platform.audit import permissions as audit_perms

# Every registered (code, description) pair, module-owned.
_SOURCES: Final[tuple[tuple[tuple[str, str], ...], ...]] = (
    CATALOGUE,
    BRANCH_CATALOGUE,
    PLATFORM_CATALOGUE,
    PLATFORM_GRANT_CATALOGUE,
    org_perms.PERMISSIONS,
    org_loc_perms.PERMISSIONS,
    org_perms.PLATFORM_PERMISSIONS,
    audit_perms.PERMISSIONS,
    audit_perms.PLATFORM_PERMISSIONS,
    fiscal_perms.PERMISSIONS,
    config_perms.PERMISSIONS,
    mdm_perms.PERMISSIONS,
    mdm_product_perms.PERMISSIONS,
    mdm_uom_perms.PERMISSIONS,
    mdm_import_perms.PERMISSIONS,
    procurement_perms.PERMISSIONS,
)

ALL_PERMISSIONS: Final[tuple[tuple[str, str], ...]] = tuple(
    pair for source in _SOURCES for pair in source
)

ORGANIZATION_PERMISSIONS: Final[frozenset[str]] = frozenset(
    code for code, _ in ALL_PERMISSIONS if not is_platform_code(code)
)

PLATFORM_PERMISSIONS: Final[frozenset[str]] = frozenset(
    code for code, _ in ALL_PERMISSIONS if is_platform_code(code)
)

# --- Bootstrap authorization policies (explicit, least privilege) ---
#
# org_admin is the organization's top administrative role. It holds EVERY
# organization-scoped capability across all implemented modules, and NO platform
# capability. Platform exclusion is structural (prefix classification) and is
# additionally asserted by a contract test.
#
# platform_admin holds ONLY platform capabilities. It is never granted organization
# capabilities implicitly; cross-organization work uses explicit platform paths.

ORG_ADMIN_PERMISSIONS: Final[frozenset[str]] = ORGANIZATION_PERMISSIONS
PLATFORM_ADMIN_PERMISSIONS: Final[frozenset[str]] = PLATFORM_PERMISSIONS


def describe(code: str) -> str:
    for known, description in ALL_PERMISSIONS:
        if known == code:
            return description
    raise KeyError(code)
