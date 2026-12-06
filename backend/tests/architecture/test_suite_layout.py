# Architecture guard for the test-suite import layout.
#
# Test directories intentionally have NO __init__.py. Under pytest's default
# "prepend" import mode this makes each test module a top-level module named after
# its file. That is only safe while basenames are unique across the whole suite.
#
# Adding __init__.py to a test directory without also adding it to every parent
# produces a truncated package name (e.g. two directories both claiming to be
# "config"), which collides in sys.modules and breaks collection.
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]


def test_no_init_files_inside_test_directories() -> None:
    offenders = sorted(str(p.relative_to(TESTS_ROOT)) for p in TESTS_ROOT.rglob("__init__.py"))
    assert not offenders, (
        "Test directories must not contain __init__.py; it truncates the package "
        "name and collides in sys.modules. Offenders: " + ", ".join(offenders)
    )


def test_test_module_basenames_are_unique() -> None:
    seen: dict[str, list[str]] = defaultdict(list)
    for path in sorted(TESTS_ROOT.rglob("test_*.py")):
        seen[path.name].append(str(path.relative_to(TESTS_ROOT)))
    duplicates = {name: paths for name, paths in seen.items() if len(paths) > 1}
    assert not duplicates, f"Duplicate test basenames would collide on import: {duplicates}"
