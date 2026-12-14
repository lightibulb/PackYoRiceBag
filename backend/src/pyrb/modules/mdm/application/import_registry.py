"""Pure import field registry (P2.5). No ORM, no HTTP, no infrastructure.

Headers ARE the field names. There is no persisted mapping profile because a
mapping table would duplicate this code-owned catalogue.

PROTECTED names can never be mapped: server-controlled identity, tenant
ownership, audit metadata, lifecycle and derived columns.

Reference columns are resolved by CODE inside the caller's organization, never
by client-supplied UUID. That is what makes cross-tenant reference injection
impossible through an import file.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

KIND_TEXT: Final = "text"
KIND_CODE: Final = "code"
KIND_DECIMAL: Final = "decimal"
KIND_BOOL: Final = "bool"
KIND_ENUM: Final = "enum"
KIND_REF: Final = "ref"
KIND_CODE_LIST: Final = "code_list"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str
    required: bool
    max_length: int = 255
    choices: tuple[str, ...] = ()
    ref_entity: str = ""
    help_text: str = ""


@dataclass(frozen=True)
class EntitySpec:
    entity_type: str
    natural_key_field: str
    fields: tuple[FieldSpec, ...]
    order: int
    help_text: str

    @property
    def headers(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)

    @property
    def required_headers(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields if f.required)


_DIMENSIONS: Final = ("mass", "length", "area", "volume", "count", "time")

ENTITY_SPECS: Final[tuple[EntitySpec, ...]] = (
    EntitySpec(
        entity_type="unit",
        natural_key_field="code",
        order=1,
        help_text=(
            "Custom units only. Provision the standard SI catalogue first; "
            "reserved codes are rejected. factor_to_canonical is an exact "
            "decimal string, never a float. MAUND must be defined explicitly."
        ),
        fields=(
            FieldSpec("code", KIND_CODE, True, 20, help_text="Unique per org."),
            FieldSpec("name", KIND_TEXT, True, 255),
            FieldSpec("dimension_code", KIND_ENUM, True, 20, _DIMENSIONS),
            FieldSpec("factor_to_canonical", KIND_DECIMAL, True, 40),
            FieldSpec("symbol", KIND_TEXT, False, 12),
        ),
    ),
    EntitySpec(
        entity_type="product_category",
        natural_key_field="code",
        order=2,
        help_text=(
            "Order rows parents-first. parent_code may reference a category "
            "created earlier in the same file or one that already exists."
        ),
        fields=(
            FieldSpec("code", KIND_CODE, True, 40),
            FieldSpec("name", KIND_TEXT, True, 255),
            FieldSpec("parent_code", KIND_REF, False, 40, (), "product_category"),
        ),
    ),
    EntitySpec(
        entity_type="product_attribute",
        natural_key_field="code",
        order=3,
        help_text=(
            "options is a pipe-separated list of lowercase codes, required for "
            "value_type=enum and forbidden otherwise. min_value/max_value apply "
            "only to decimal and integer."
        ),
        fields=(
            FieldSpec("code", KIND_CODE, True, 40),
            FieldSpec("name", KIND_TEXT, True, 255),
            FieldSpec(
                "value_type",
                KIND_ENUM,
                True,
                20,
                ("text", "decimal", "integer", "boolean", "enum"),
            ),
            FieldSpec("is_variant_defining", KIND_BOOL, False, 8),
            FieldSpec("options", KIND_CODE_LIST, False, 500),
            FieldSpec("min_value", KIND_DECIMAL, False, 40),
            FieldSpec("max_value", KIND_DECIMAL, False, 40),
        ),
    ),
    EntitySpec(
        entity_type="party",
        natural_key_field="external_ref",
        order=4,
        help_text=(
            "external_ref is REQUIRED for imports: it is the hard-unique "
            "idempotency key per organization. Parties have no code column, so "
            "a name alone cannot make re-import safe."
        ),
        fields=(
            FieldSpec("party_type", KIND_ENUM, True, 20, ("individual", "organization")),
            FieldSpec("display_name", KIND_TEXT, True, 255),
            FieldSpec("external_ref", KIND_TEXT, True, 64),
            FieldSpec("legal_name", KIND_TEXT, False, 255),
            FieldSpec("trading_name", KIND_TEXT, False, 255),
            FieldSpec("registration_number", KIND_TEXT, False, 64),
        ),
    ),
    EntitySpec(
        entity_type="product",
        natural_key_field="code",
        order=5,
        help_text="category_code must already exist and be active.",
        fields=(
            FieldSpec("code", KIND_CODE, True, 40),
            FieldSpec("name", KIND_TEXT, True, 255),
            FieldSpec("product_type", KIND_ENUM, True, 20, ("goods", "service")),
            FieldSpec("description", KIND_TEXT, False, 2000),
            FieldSpec("category_code", KIND_REF, False, 40, (), "product_category"),
            FieldSpec("brand_name", KIND_TEXT, False, 255),
            FieldSpec("barcode", KIND_TEXT, False, 64),
            FieldSpec("external_ref", KIND_TEXT, False, 64),
        ),
    ),
    EntitySpec(
        entity_type="product_unit",
        natural_key_field="product_code",
        order=6,
        help_text=(
            "Assigns a permitted unit to a product. The first active assignment "
            "becomes the base unit. Dimensions must match the base unit."
        ),
        fields=(
            FieldSpec("product_code", KIND_REF, True, 40, (), "product"),
            FieldSpec("unit_code", KIND_REF, True, 20, (), "unit"),
        ),
    ),
    EntitySpec(
        entity_type="product_conversion",
        natural_key_field="product_code",
        order=7,
        help_text=(
            "Product-scoped packaging bridge, e.g. BAG -> KG 50. Never a "
            "universal conversion. One active definition per unit pair."
        ),
        fields=(
            FieldSpec("product_code", KIND_REF, True, 40, (), "product"),
            FieldSpec("from_unit_code", KIND_REF, True, 20, (), "unit"),
            FieldSpec("to_unit_code", KIND_REF, True, 20, (), "unit"),
            FieldSpec("factor", KIND_DECIMAL, True, 40),
        ),
    ),
)

ENTITY_TYPES: Final = frozenset(spec.entity_type for spec in ENTITY_SPECS)
SPECS_BY_TYPE: Final = {spec.entity_type: spec for spec in ENTITY_SPECS}
DEPENDENCY_ORDER: Final = tuple(
    spec.entity_type for spec in sorted(ENTITY_SPECS, key=lambda s: s.order)
)

# Never mappable. Server-controlled identity, tenancy, audit, lifecycle, derived.
PROTECTED_HEADERS: Final = frozenset(
    {
        "id",
        "organization_id",
        "org_id",
        "created_by_id",
        "updated_by_id",
        "created_at",
        "updated_at",
        "deactivated_at",
        "status",
        "is_active",
        "is_base",
        "is_canonical",
        "is_system_defined",
        "combination_key",
        "name_normalized",
        "display_name_normalized",
        "phone_normalized",
        "parent_id",
        "category_id",
        "product_id",
        "unit_id",
        "attribute_id",
        "from_unit_id",
        "to_unit_id",
        "warehouse_id",
        "job_id",
        "row_number",
        "entity_id",
        "file_sha256",
        "mode",
        "factor_source",
        "factor_target",
        "assigned_by_id",
        "reactivated_by_id",
        "deactivated_by_id",
    }
)

# Deferred with rationale (P25-01). NOT importable in P2.5.
DEFERRED_ENTITY_TYPES: Final = frozenset(
    {
        "warehouse",
        "storage_location",
        "product_variant",
        "party_contact",
        "party_address",
        "party_role",
    }
)
