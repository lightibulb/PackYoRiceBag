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

# Descriptions MUST match migration 0014. Note the two iam:platform.* codes:
# classification is by CODE PREFIX, not by owning module.
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (PLATFORM_SYSTEM_CONFIG_READ, "Read platform-level configuration values."),
    (PLATFORM_SYSTEM_CONFIG_UPDATE, "Update platform-level configuration values."),
    (ORG_CONFIG_READ, "Read organization configuration."),
    (ORG_CONFIG_UPDATE, "Update organization configuration."),
    (BRANCH_CONFIG_READ, "Read branch configuration."),
    (BRANCH_CONFIG_UPDATE, "Update branch configuration."),
)
