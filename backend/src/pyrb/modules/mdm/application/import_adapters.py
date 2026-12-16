"""P2.5 entity adapters. THE CORE PRINCIPLE: an import never bypasses business
rules, because every write is delegated to the existing command handler that
already enforces authorization, tenancy, validation, audit and constraints.

P25-18: normal module imports (no __import__ gate evasion).
P25-27: the party and product handlers return DIFFERENT warning-list types, so
their throwaway bindings have distinct names.
P25-31: executing an import requires the TARGET ENTITY's create capability in
addition to mdm:imports.execute. The delegated handlers re-check it (AC-02), so
an import can never escalate privilege. require_entity_capability is called by
BOTH preview and execution: a preview that ignored it would report success while
execution failed every row for a predictable reason, which the specification
forbids (no weak validation path).
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.mdm.application import permissions as party_perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import (
    attributes,
    categories,
    parties,
    product_conversions,
    product_units,
    products,
    units,
)
from pyrb.modules.mdm.application.import_registry import KIND_REF, EntitySpec
from pyrb.modules.mdm.application.import_rules import RowIssue
from pyrb.modules.mdm.infrastructure.governance_repositories import GovernanceRepository
from pyrb.modules.mdm.infrastructure.uom_repositories import (
    ProductUnitRepository,
    UnitRepository,
)

# Domain conflict codes meaning "this record already exists" -> idempotent skip.
ALREADY_EXISTS_CODES: Final[frozenset[str]] = frozenset(
    {
        "mdm.party_conflict",
        "mdm.category_conflict",
        "mdm.product_conflict",
        "mdm.attribute_conflict",
        "mdm.unit_conflict",
        "mdm.product_unit_conflict",
        "mdm.product_conversion_conflict",
    }
)

# The capability the delegated handler will demand. Preview AND execution both
# check this, so they agree on every predictable outcome.
REQUIRED_CAPABILITY: Final[dict[str, str]] = {
    "party": party_perms.PARTIES_CREATE,
    "product_category": product_perms.PRODUCT_CATEGORIES_MANAGE,
    "product": product_perms.PRODUCTS_CREATE,
    "product_attribute": product_perms.PRODUCT_ATTRIBUTES_MANAGE,
    "unit": uom_perms.UNITS_MANAGE,
    "product_unit": uom_perms.PRODUCT_UNITS_MANAGE,
    "product_conversion": uom_perms.PRODUCT_CONVERSIONS_MANAGE,
}


class UnresolvedReferenceError(Exception):
    """Internal signal: a referenced code does not exist in this organization."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"{field}={code}")
        self.field = field
        self.code = code


def require_entity_capability(context: AuthorizationContext, spec: EntitySpec) -> None:
    """Fail fast when the actor cannot create this entity through the normal API.

    An import is not a privilege escalation path: holding mdm:imports.execute
    alone is deliberately insufficient.
    """
    required = REQUIRED_CAPABILITY[spec.entity_type]
    if not context.has(required):
        raise AuthorizationDeniedError()


def resolve_references(
    session: SASession,
    org_id: uuid.UUID,
    spec: EntitySpec,
    values: dict[str, Any],
    declared: dict[str, set[str]] | None = None,
) -> dict[str, uuid.UUID]:
    """Resolve every ref column to a UUID inside the caller's organization.

    Preview also accepts codes declared by earlier rows of the SAME file, since
    those rows are already committed when execution reaches the referencing row
    (parents-first ordering).
    """
    repo = GovernanceRepository(session)
    resolved: dict[str, uuid.UUID] = {}
    for field in spec.fields:
        if field.kind != KIND_REF or field.name not in values:
            continue
        code = str(values[field.name]).strip().upper()
        # F3: references must resolve to ACTIVE records, exactly as the
        # delegated handlers require. Identity probes stay status-agnostic.
        if field.ref_entity == "product_category":
            found = repo.active_category_id_by_code(org_id, code)
        elif field.ref_entity == "product":
            found = repo.active_product_id_by_code(org_id, code)
        else:
            found = repo.active_unit_id_by_code(org_id, code)
        if found is not None:
            resolved[field.name] = found
            continue
        if declared is not None and code in declared.get(field.ref_entity, set()):
            continue
        raise UnresolvedReferenceError(field.name, code)
    return resolved


def existing_entity_id(
    session: SASession,
    org_id: uuid.UUID,
    spec: EntitySpec,
    values: dict[str, Any],
    resolved: dict[str, uuid.UUID],
) -> uuid.UUID | None:
    """Exact-identity probe used by preview to classify already_exists rows."""
    repo = GovernanceRepository(session)
    kind = spec.entity_type
    if kind == "party":
        return repo.party_id_by_external_ref(org_id, str(values["external_ref"]))
    if kind == "product_category":
        return repo.category_id_by_code(org_id, str(values["code"]))
    if kind == "product":
        return repo.product_id_by_code(org_id, str(values["code"]))
    if kind == "product_attribute":
        return repo.attribute_id_by_code(org_id, str(values["code"]))
    if kind == "unit":
        return repo.unit_id_by_code(org_id, str(values["code"]))
    if kind == "product_unit":
        if "product_code" not in resolved or "unit_code" not in resolved:
            return None
        return repo.product_unit_pair(org_id, resolved["product_code"], resolved["unit_code"])
    if "product_code" not in resolved or "from_unit_code" not in resolved:
        return None
    if "to_unit_code" not in resolved:
        return None
    return repo.active_conversion_pair(
        org_id, resolved["product_code"], resolved["from_unit_code"], resolved["to_unit_code"]
    )


def create_record(
    session: SASession,
    context: AuthorizationContext,
    spec: EntitySpec,
    values: dict[str, Any],
    resolved: dict[str, uuid.UUID],
) -> uuid.UUID:
    """Delegate to the existing handler and return the created record id.

    party and product handlers return (record, warnings) TUPLES with DIFFERENT
    warning types; the others return the record directly (P2.2 RC5 / P25-27).
    """
    kind = spec.entity_type
    if kind == "party":
        party, _party_warnings = parties.handle_create_party(
            session,
            context,
            party_type=values["party_type"],
            display_name=values["display_name"],
            external_ref=values["external_ref"],
            legal_name=values.get("legal_name"),
            trading_name=values.get("trading_name"),
            registration_number=values.get("registration_number"),
        )
        return party.id
    if kind == "product_category":
        category = categories.handle_create_category(
            session,
            context,
            code=values["code"],
            name=values["name"],
            parent_id=resolved.get("parent_code"),
        )
        return category.id
    if kind == "product_attribute":
        options = values.get("options")
        attribute = attributes.handle_create_attribute(
            session,
            context,
            code=values["code"],
            name=values["name"],
            value_type=values["value_type"],
            is_variant_defining=bool(values.get("is_variant_defining", False)),
            options=(None if options is None else [{"code": code} for code in options]),
            min_value=values.get("min_value"),
            max_value=values.get("max_value"),
        )
        return attribute.id
    if kind == "unit":
        unit = units.handle_create_unit(
            session,
            context,
            code=values["code"],
            name=values["name"],
            dimension_code=values["dimension_code"],
            factor_to_canonical=values["factor_to_canonical"],
            symbol=values.get("symbol"),
        )
        return unit.id
    if kind == "product":
        product, _product_warnings = products.handle_create_product(
            session,
            context,
            code=values["code"],
            name=values["name"],
            product_type=values["product_type"],
            description=values.get("description"),
            category_id=resolved.get("category_code"),
            brand_name=values.get("brand_name"),
            barcode=values.get("barcode"),
            external_ref=values.get("external_ref"),
        )
        return product.id
    if kind == "product_unit":
        assignment = product_units.handle_assign_product_unit(
            session, context, product_id=resolved["product_code"], unit_id=resolved["unit_code"]
        )
        return assignment.id
    conversion = product_conversions.handle_create_product_conversion(
        session,
        context,
        product_id=resolved["product_code"],
        from_unit_id=resolved["from_unit_code"],
        to_unit_id=resolved["to_unit_code"],
        factor=values["factor"],
    )
    return conversion.id


def state_dependent_issues(
    session: SASession,
    org_id: uuid.UUID,
    spec: EntitySpec,
    resolved: dict[str, uuid.UUID],
) -> list[RowIssue]:
    """P2RES parity §8: rules needing DATABASE reads, shared by preview.

    product_unit dimension compatibility depends on the product's CURRENT base
    unit, so it cannot be a pure rule. Preview evaluates it here; execution
    re-checks it inside its own transaction because the base may change.
    """
    if spec.entity_type != "product_unit":
        return []
    product_id = resolved.get("product_code")
    unit_id = resolved.get("unit_code")
    if product_id is None or unit_id is None:
        return []
    base = ProductUnitRepository(session).active_base(product_id)
    if base is None:
        return []
    units = UnitRepository(session)
    base_unit = units.get_in_org(base.unit_id, org_id)
    new_unit = units.get_in_org(unit_id, org_id)
    if base_unit is None or new_unit is None:
        return []
    if base_unit.dimension_code != new_unit.dimension_code:
        return [
            RowIssue(
                "unit_code",
                "dimension_mismatch",
                "Unit dimension differs from the product base dimension.",
                "Use a unit of the same measurement dimension.",
                True,
            )
        ]
    return []
