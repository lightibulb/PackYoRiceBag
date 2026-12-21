# P1.5 config registry unit tests. No database.
from __future__ import annotations

import pytest

from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
    ConfigInvalidValueError,
    SettingDefinition,
    all_keys,
    definitions,
    get,
    register,
    unregister_test_keys,
)


def test_foundation_keys_are_registered() -> None:
    keys = set(all_keys())
    assert keys >= {
        "org.default_timezone",
        "org.default_currency",
        "org.date_format",
        "org.default_unit",
        "org.locale",
    }


def test_current_catalogue_has_no_secret_settings_or_non_scalar_json_values() -> None:
    catalogue = definitions()
    assert catalogue
    for defn in catalogue:
        assert defn.sensitive is False, defn.key
        assert defn.value_type == "string", defn.key
        for bad in ({}, [], 0, 1.5, True, None):
            with pytest.raises(ConfigInvalidValueError):
                defn.validate(bad)


def test_timezone_accepts_branch_scope() -> None:
    defn = get("org.default_timezone")
    assert defn is not None
    assert defn.accepts_scope(SCOPE_BRANCH)
    assert defn.accepts_scope(SCOPE_ORGANIZATION)
    assert defn.accepts_scope(SCOPE_SYSTEM)
    assert defn.default == "UTC"


def test_locale_does_not_accept_branch_scope() -> None:
    defn = get("org.locale")
    assert defn is not None
    assert not defn.accepts_scope(SCOPE_BRANCH)
    assert defn.accepts_scope(SCOPE_ORGANIZATION)
    assert defn.accepts_scope(SCOPE_SYSTEM)


def test_currency_default_is_explicitly_unset() -> None:
    defn = get("org.default_currency")
    assert defn is not None
    assert defn.default is None


def test_date_format_validates_shape() -> None:
    defn = get("org.date_format")
    assert defn is not None
    assert defn.validate("YYYY-MM-DD") == "YYYY-MM-DD"
    assert defn.validate("DD/MM/YYYY") == "DD/MM/YYYY"
    with pytest.raises(ConfigInvalidValueError):
        defn.validate("not-a-format")
    with pytest.raises(ConfigInvalidValueError):
        defn.validate(42)


def test_currency_validates_against_enum() -> None:
    defn = get("org.default_currency")
    assert defn is not None
    assert defn.validate("PKR") == "PKR"
    with pytest.raises(ConfigInvalidValueError):
        defn.validate("XXX")
    with pytest.raises(ConfigInvalidValueError):
        defn.validate(100)


def test_default_unit_validates_against_enum() -> None:
    defn = get("org.default_unit")
    assert defn is not None
    assert defn.validate("kg") == "kg"
    assert defn.validate("maund") == "maund"
    with pytest.raises(ConfigInvalidValueError):
        defn.validate("pounds")


def test_register_rejects_duplicates_and_unknown_scope() -> None:
    duplicate = SettingDefinition(
        key="org.default_timezone",
        description="dup",
        value_type="string",
        validate=lambda v: v,
        allowed_scopes=frozenset({SCOPE_SYSTEM}),
    )
    with pytest.raises(ValueError):
        register(duplicate)

    bad_scope = SettingDefinition(
        key="tests.unit.bad_scope_key",
        description="x",
        value_type="string",
        validate=lambda v: v,
        allowed_scopes=frozenset({"galactic"}),
    )
    with pytest.raises(ValueError):
        register(bad_scope)


def test_unregister_test_keys_does_not_affect_production_registry() -> None:
    test_defn = SettingDefinition(
        key="tests.unit.unregister_key",
        description="x",
        value_type="string",
        validate=lambda v: v,
        allowed_scopes=frozenset({SCOPE_SYSTEM}),
    )
    register(test_defn)
    assert get("tests.unit.unregister_key") is not None
    unregister_test_keys("tests.unit.unregister_key")
    assert get("tests.unit.unregister_key") is None
    assert get("org.default_timezone") is not None
