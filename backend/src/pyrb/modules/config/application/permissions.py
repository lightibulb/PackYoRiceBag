"""Configuration permission codes. Seeded by migration 0014.

Decision D12: platform (system-scope) permissions reuse the iam:platform.* prefix so
is_platform_code() enforces them without a parallel authorization framework.
Organization and branch permissions use the config:* namespace.
"""

from __future__ import annotations

from typing import Final

PLATFORM_SYSTEM_CONFIG_READ: Final = "iam:platform.system_config.read"
PLATFORM_SYSTEM_CONFIG_UPDATE: Final = "iam:platform.system_config.update"

ORG_CONFIG_READ: Final = "config:organization.read"
ORG_CONFIG_UPDATE: Final = "config:organization.update"

BRANCH_CONFIG_READ: Final = "config:branch.read"
BRANCH_CONFIG_UPDATE: Final = "config:branch.update"
