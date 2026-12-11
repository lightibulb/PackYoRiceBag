"""Final CI gate: every mandatory test actually ran, none skipped or xfailed.

P0.4 D15. A green pipeline that silently deselected a mandatory category is a
failure state. This compares COLLECTED node ids per marker against the node ids
recorded in the junit reports produced by the executing stages.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MANDATORY = (
    "unit",
    "architecture",
    "integration",
    "db",
    "concurrency",
    "legacy_upgrade",
)


def collected(marker: str | None) -> set[tuple[str, str]]:
    cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q"]
    if marker:
        cmd += ["-m", marker]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit(f"ABORT: collection failed for marker {marker!r}")
    out: set[tuple[str, str]] = set()
    for line in proc.stdout.splitlines():
        if "::" not in line:
            continue
        path, _, rest = line.partition("::")
        out.add((path.strip(), rest.strip()))
    if not out:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit(f"ABORT: marker {marker!r} collected nothing")
    return out


def executed(reports: Path) -> tuple[set[tuple[str, str]], list[str]]:
    seen: set[tuple[str, str]] = set()
    problems: list[str] = []
    files = sorted(reports.glob("junit-*.xml"))
    if not files:
        raise SystemExit(f"ABORT: no junit reports in {reports}")
    for path in files:
        tree = ET.parse(path)
        for case in tree.iter("testcase"):
            name = case.get("name") or ""
            file_attr = case.get("file")
            if not file_attr:
                cls = case.get("classname") or ""
                file_attr = cls.replace(".", "/") + ".py"
            seen.add((file_attr, name))
            for bad in ("skipped", "failure", "error"):
                if case.find(bad) is not None:
                    problems.append(f"{path.name}: {file_attr}::{name} -> {bad}")
    return seen, problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", default="reports")
    args = parser.parse_args()

    ran, problems = executed(Path(args.reports))
    everything = collected(None)

    missing: list[str] = []
    for marker in MANDATORY:
        expected = collected(marker)
        gap = expected - ran
        if gap:
            missing.append(f"{marker}: {len(gap)} not executed, e.g. {sorted(gap)[:3]}")

    orphan = everything - ran
    if orphan:
        missing.append(f"unexecuted tests: {len(orphan)}, e.g. {sorted(orphan)[:3]}")

    if problems:
        sys.stderr.write("SKIPPED/FAILED TESTS:\n" + "\n".join(problems[:40]) + "\n")
    if missing:
        sys.stderr.write("MANDATORY COVERAGE GAPS:\n" + "\n".join(missing) + "\n")
    if problems or missing:
        return 1
    sys.stdout.write(
        f"marker-union gate PASSED: {len(ran)} tests executed, "
        f"{len(everything)} collected, 0 skipped/xfailed\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
