# Batch A1 contract tests. No database.
#
# These pin the authoritative permission set so drift between module catalogues,
# bootstrap policies, and migration seed literals fails CI instead of silently
# producing an administrator who cannot administer.
from __future__ import annotations

import re
from pathlib import Path

from pyrb.modules.iam.application.permissions import CATALOGUE, is_platform_code
from pyrb.permission_registry import (
    ALL_PERMISSIONS,
    ORG_ADMIN_PERMISSIONS,
    ORGANIZATION_PERMISSIONS,
    PLATFORM_ADMIN_PERMISSIONS,
    PLATFORM_PERMISSIONS,
    describe,
)

MIGRATIONS = Path(__file__).resolve().parents[3] / "alembic" / "versions"

EXPECTED_ORG_CODES = frozenset(
    {
        "org:organizations.read",
        "org:organizations.update",
        "org:branches.read",
        "org:branches.create",
        "org:branches.update",
        "org:branches.deactivate",
        "org:warehouses.read",
        "org:warehouses.create",
        "org:warehouses.update",
        "org:warehouses.deactivate",
        "audit:events.read",
        "fiscal:years.read",
        "fiscal:years.create",
        "fiscal:years.close",
        "fiscal:periods.read",
        "fiscal:periods.create",
        "fiscal:periods.generate",
        "fiscal:periods.close",
        "fiscal:periods.reopen",
        "config:organization.read",
        "config:organization.update",
        "config:branch.read",
        "config:branch.update",
        "mdm:parties.read",
        "mdm:parties.create",
        "mdm:parties.update",
        "mdm:parties.deactivate",
        "mdm:party_roles.assign",
        "mdm:party_roles.revoke",
        "mdm:party_contacts.manage",
        "mdm:party_addresses.manage",
        "mdm:products.read",
        "mdm:products.create",
        "mdm:products.update",
        "mdm:products.deactivate",
        "mdm:product_categories.manage",
        "mdm:product_variants.manage",
        "mdm:product_attributes.manage",
        "mdm:units.read",
        "mdm:units.manage",
        "mdm:product_units.manage",
        "mdm:product_conversions.manage",
        "org:locations.read",
        "org:locations.create",
        "org:locations.update",
        "org:locations.reparent",
        "org:locations.deactivate",
        "mdm:governance.read",
        "mdm:imports.read",
        "mdm:imports.create",
        "mdm:imports.preview",
        "mdm:imports.execute",
        "mdm:imports.retention.manage",
        "mdm:master_data.export",
        "procurement:contracts.read",
        "procurement:contracts.create",
        "procurement:contracts.update",
        "procurement:contracts.submit",
        "procurement:contracts.approve",
        "procurement:contracts.amend",
        "procurement:contracts.cancel",
        "procurement:contracts.close",
        "procurement:purchase_orders.read",
        "procurement:purchase_orders.create",
        "procurement:purchase_orders.update",
        "procurement:purchase_orders.submit",
        "procurement:purchase_orders.approve",
        "procurement:purchase_orders.issue",
        "procurement:purchase_orders.cancel",
        "procurement:gate_entries.read",
        "procurement:gate_entries.register",
        "procurement:gate_entries.depart",
        "procurement:weighbridge_stations.read",
        "procurement:weighbridge_stations.manage",
        "procurement:weighbridge_tickets.read",
        "procurement:weighbridge_tickets.create",
        "procurement:weighbridge_tickets.weigh",
        "procurement:weighbridge_tickets.reweigh",
        "procurement:weighbridge_tickets.finalize",
        "procurement:weighbridge_tickets.void",
        "procurement:operations.read",
        "procurement:quality_specifications.read",
        "procurement:quality_specifications.manage",
        "procurement:quality_specifications.approve",
        "procurement:quality_inspections.read",
        "procurement:quality_inspections.create",
        "procurement:quality_inspections.record",
        "procurement:quality_inspections.evaluate",
        "procurement:quality_inspections.finalize",
        "procurement:quality_inspections.override",
        "procurement:quality_inspections.reinspect",
        "procurement:quality_inspections.void",
        "procurement:quality_operations.read",
        "procurement:purchase_receipts.read",
        "procurement:purchase_receipts.create",
        "procurement:purchase_receipts.update",
        "procurement:purchase_receipts.post",
        "procurement:purchase_receipts.cancel",
        "procurement:purchase_receipts.reverse",
        "procurement:reconciliations.read",
        "procurement:reconciliations.create",
        "procurement:reconciliations.calculate",
        "procurement:reconciliations.resolve_discrepancy",
        "procurement:reconciliations.approve",
        "procurement:reconciliations.cancel",
        "procurement:reconciliations.supersede",
        "procurement:settlement_preparations.read",
        "procurement:settlement_preparations.prepare",
        "procurement:settlement_preparations.cancel",
    }
)

EXPECTED_PLATFORM_CODES = frozenset(
    {
        "iam:platform.users.deactivate",
        "iam:platform.users.activate",
        "iam:platform.system_config.read",
        "iam:platform.system_config.update",
        "iam:platform.roles.revoke",
        "iam:platform.audit.read",
        "iam:platform.organizations.create",
    }
)


def test_no_duplicate_codes() -> None:
    codes = [code for code, _ in ALL_PERMISSIONS]
    assert len(codes) == len(set(codes))


def test_every_code_has_a_description() -> None:
    for code, description in ALL_PERMISSIONS:
        assert description.strip()
        assert describe(code) == description


def test_frozen_iam_catalogue_is_untouched() -> None:
    assert len(CATALOGUE) == 17


def test_organization_policy_covers_every_implemented_org_module() -> None:
    assert EXPECTED_ORG_CODES <= ORG_ADMIN_PERMISSIONS


def test_platform_policy_is_exactly_the_platform_codes() -> None:
    assert PLATFORM_ADMIN_PERMISSIONS == EXPECTED_PLATFORM_CODES


def test_policies_are_disjoint_and_complete() -> None:
    assert ORG_ADMIN_PERMISSIONS.isdisjoint(PLATFORM_ADMIN_PERMISSIONS)
    assert {
        code for code, _ in ALL_PERMISSIONS
    } == ORG_ADMIN_PERMISSIONS | PLATFORM_ADMIN_PERMISSIONS


def test_org_admin_can_never_hold_a_platform_capability() -> None:
    assert not any(is_platform_code(code) for code in ORG_ADMIN_PERMISSIONS)


def test_platform_admin_holds_only_platform_capabilities() -> None:
    assert all(is_platform_code(code) for code in PLATFORM_ADMIN_PERMISSIONS)


def test_classification_matches_resolver_partition() -> None:
    assert ORGANIZATION_PERMISSIONS == ORG_ADMIN_PERMISSIONS
    assert PLATFORM_PERMISSIONS == PLATFORM_ADMIN_PERMISSIONS


def test_migration_seed_codes_match_the_registry() -> None:
    """Every registry code must be seeded by some migration, and vice versa."""
    seeded: set[str] = set()
    pattern = re.compile(r'"([a-z][a-z0-9_]*:[a-z][a-z0-9_.]*)"')
    for path in sorted(MIGRATIONS.glob("00*.py")):
        text = path.read_text(encoding="utf-8")
        if "iam.permission" not in text:
            continue
        seeded.update(pattern.findall(text))
        # 0003 seeds by iterating the runtime CATALOGUE, so it contains no literal
        # IAM codes. That is the R6 finding. test_catalogue_frozen independently
        # pins CATALOGUE to the frozen 17; together the two tests establish that
        # the registry is fully seeded without this test becoming circular.
        if "permissions import CATALOGUE" in text:
            seeded.update(code for code, _ in CATALOGUE)

    registered = {code for code, _ in ALL_PERMISSIONS}
    assert registered == seeded, (
        f"registered but never seeded: {sorted(registered - seeded)}; "
        f"seeded but not registered: {sorted(seeded - registered)}"
    )
