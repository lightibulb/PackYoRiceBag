"""Prove a CI run belongs to a specific commit AND executed required suites.

P2R-29. Two failure modes this exists to prevent:
  * reporting green from an EARLIER commit than the working tree;
  * assuming a suite ran because the job passed. With `pytest -q`, passing test
    names are not printed, so per-suite proof requires the JUnit artifacts.

Exit codes:
    0  FULL    - head matches, run succeeded, every required suite found
    2  PARTIAL - head matches and run succeeded, but per-suite proof unavailable
    1  FAIL    - mismatch, non-success conclusion, or a required suite missing

The JUnit XML parsed here is our OWN CI output, not untrusted input (same
accepted category as scripts/assert_test_coverage.py). scripts/ is outside CI's
lint perimeter (src tests).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REQUIRED_SUITES: tuple[str, ...] = (
    "test_import_lock_ownership",
    "test_import_payload_retention",
    "test_import_payload_expiry",
    "test_import_row_state_machine",
    "test_import_approval_audit",
    "test_import_reference_and_parity",
    "test_import_duplicate_keys",
    "test_import_body_limit",
    "test_location_effective_status",
    "test_import_concurrency",
    "test_location_concurrency",
    "test_retention_lifecycle",
    "test_retention_concurrency",
    "test_retention_execution_race",
    "test_retention_bootstrap_provisioning",
    "test_import_parity_extra",
    "test_import_lock_capacity",
    "test_retention_cli_cookies",
    "test_reconciliation_happy_path_approval_settlement_and_supplier_summary",
    "test_contract_summary_includes_posted_receipts_before_reconciliation",
    "test_database_immutability_and_constraint_guards",
    "test_database_immutability_append_only_and_receipt_guards",
    "test_database_immutability_and_append_only_guards",
    "test_runtime_role_cannot_mutate_weighment_history_or_finalized_ticket",
    "test_post_receipt_creates_inventory_lot_movement_balance_and_progress",
    "test_concurrent_approval_single_audit_and_state",
    "test_populated_0051_upgrade_to_0052_backfills_numeric_value_kind",
)


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, check=False)


def _gh(args: list[str]) -> str:
    proc = _run(["gh", *args])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"gh {' '.join(args)} failed")
    return proc.stdout


def _git_head() -> str:
    proc = _run(["git", "rev-parse", "HEAD"])
    if proc.returncode != 0:
        raise RuntimeError("git rev-parse HEAD failed")
    return proc.stdout.strip()


def _junit_names(directory: Path) -> set[str]:
    found: set[str] = set()
    for path in directory.rglob("*.xml"):
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            continue
        for case in tree.iter("testcase"):
            found.add(f"{case.get('classname', '')}.{case.get('name', '')}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expect-head")
    parser.add_argument("--evidence-out", default=".gate-logs/ci-evidence.json")
    args = parser.parse_args()

    try:
        meta = json.loads(
            _gh([
                "run", "view", args.run_id,
                "--json", "headSha,conclusion,status,headBranch,event,url",
            ])
        )
        head = args.expect_head or _git_head()
    except (RuntimeError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"ABORT: {exc}\n")
        return 1

    run_sha = meta.get("headSha", "")
    conclusion = meta.get("conclusion", "")
    status = meta.get("status", "")
    sys.stdout.write(f"run       : {args.run_id}\n")
    sys.stdout.write(f"url       : {meta.get('url', '')}\n")
    sys.stdout.write(f"run sha   : {run_sha}\n")
    sys.stdout.write(f"local head: {head}\n")
    sys.stdout.write(f"conclusion: {conclusion} ({status})\n")

    failures: list[str] = []
    if status != "completed":
        failures.append(f"run status is {status!r}, not 'completed'")
    if conclusion != "success":
        failures.append(f"run conclusion is {conclusion!r}, not 'success'")
    if run_sha != head:
        failures.append("run commit does NOT match the expected HEAD")

    names: set[str] = set()
    artifacts = False
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        proc = _run(["gh", "run", "download", args.run_id, "-D", str(dest)])
        if proc.returncode == 0:
            names = _junit_names(dest)
            artifacts = bool(names)
        else:
            sys.stdout.write("note: no downloadable artifacts for this run\n")

    missing = [s for s in REQUIRED_SUITES if not any(s in n for n in names)]
    marker_gate = False
    log_path = Path(".gate-logs") / f"ci-{args.run_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        log_path.write_text(_gh(["run", "view", args.run_id, "--log"]), encoding="utf-8")
        marker_gate = "marker-union gate PASSED" in log_path.read_text(encoding="utf-8")
    except (RuntimeError, OSError):
        sys.stdout.write("note: run log unavailable\n")

    if artifacts:
        sys.stdout.write(f"junit testcases parsed: {len(names)}\n")
        for suite in REQUIRED_SUITES:
            mark = "MISSING" if suite in missing else "present"
            sys.stdout.write(f"  {mark:8} {suite}\n")
        if missing:
            failures.append(f"{len(missing)} required suite(s) absent from junit")
    else:
        sys.stdout.write("per-suite proof UNAVAILABLE (no junit artifacts)\n")
    sys.stdout.write(f"marker-union gate seen in log: {marker_gate}\n")

    evidence = {
        "run_id": args.run_id,
        "url": meta.get("url", ""),
        "run_sha": run_sha,
        "expected_head": head,
        "conclusion": conclusion,
        "status": status,
        "junit_artifacts": artifacts,
        "required_suites": list(REQUIRED_SUITES),
        "missing_suites": missing,
        "marker_union_gate_observed": marker_gate,
        "verification": "FAIL" if failures else ("FULL" if artifacts else "PARTIAL"),
        "failures": failures,
    }
    out = Path(args.evidence_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(f"evidence written: {out}\n")

    if failures:
        sys.stderr.write("VERIFICATION FAILED:\n")
        for item in failures:
            sys.stderr.write(f"  - {item}\n")
        return 1
    if not artifacts:
        sys.stdout.write("PARTIAL: commit and conclusion verified; suites unproven.\n")
        return 2
    sys.stdout.write("FULL: commit, conclusion and every required suite verified.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
